"""Paired comparison of two role-card variants on the same cases: diagnostics only (L0).

"With everything else held the same, how did the candidate role card answer these cases next to
the baseline card, and what became of every run?" A reducer over records the caller supplies; it
calls no provider, reads no clock and activates nothing. The decision-quality requirement "paired
prompt comparison" (its 2026-10-22 row) and the paired prompt-evaluation contract (revision 2):

* Criteria first. ``PairedCriteria`` pins the role, the horizon, the provider and its family,
  the model, the CLI version, the charter and the project context; names the two registered role
  cards (the baseline and the candidate: the only allowed difference); declares the evidence
  source; and holds a selection window and an evaluation window separated in time: every label
  of the selection window is final before the evaluation window opens and before the criteria
  were bound (``registered_ms``). The cases of the evaluation window are on its cadence grid
  (``start_ms`` plus whole multiples of ``cadence_s``): the spacing the HAC lag of the scores
  assumes. Its hash (``sha256()``) is registered before any holdout row is read.
  ``evaluate_paired`` refuses criteria whose hash is not the registered one, and an evaluation
  earlier than ``registered_ms`` (CRITERIA), before it reads a single holdout row. It refuses an
  evaluation before every label of the window can be final (OPEN_WINDOW): the window is closed
  when it is evaluated. Boundary: the registration is the caller's. ``registered_sha256`` and
  ``registered_ms`` are what the caller attests, and a hash computed at the call passes. Proof
  that the hash was registered at ``registered_ms``, before any label was read, needs a sealed
  pre-registration store (learning plan LE10, LE13); none exists yet, so every report is
  REGISTRATION_UNQUALIFIED.
* Records. One ``PairedRecord`` per run: the record fields of the contract (``as_of_ms``,
  ``latency_ms`` and ``label_available_after_ms`` are its ``as_of``, ``latency`` and
  ``label_available_after`` in milliseconds), plus the symbol, the horizon, the request time,
  the hash of the request bytes without the card (the contract's non-card byte comparison), the
  climatology of the case's pack (its pre-outcome class counts: the forecast an ABSTAIN is scored
  as, brain plan C20), the run's outcome and its probability triplet. A run is in exactly one
  ``RunOutcome``: FORECAST, ABSTAIN, ENTER, NO_TRADE or ADVICE (an answer that passed the
  validator and grounding), or MALFORMED, UNGROUNDED, LATE or UNAVAILABLE. A provider that gave
  no answer is UNAVAILABLE, never the brain's NO_TRADE: a NO_TRADE has a validated, grounded
  response of its role.
* Pairing. A case is one episode at the pinned role and horizon: exactly one run of each card
  (else UNPAIRED), equal in every pairing key (symbol, as-of, pack, the request bytes without the
  card, the calibration and routing snapshots, the climatology, the label and its availability;
  else MISMATCH). A record off the pinned controls or with an unregistered card is OFF_CRITERIA;
  one whose as-of is outside the evaluation window or off its cadence grid is WINDOW; one
  requested, or answered (``requested_ms`` plus ``latency_ms``), after ``as_of_ms`` is FUTURE.
* Every run of a case counts. The attempt journal (``RunAttempt``: one entry per case a call
  asks about, written before the call, so a run that failed is in it) and the records match one
  to one on (card, episode, request): an attempted run without its record is DROPPED (a failed
  run left out, or a case run again with only the second run kept), a record without its attempt
  UNATTEMPTED. A FORECASTER or SCREENER call is one call per cycle for every symbol of its pack,
  so cases of one cycle may share a request. The report counts every outcome of each side apart
  and cross-tabulates the outcomes of the two sides case by case. Boundary: the journal is the
  caller's. A case removed whole (both runs with both their journal entries) is NOT detected
  here, and ``attempts_sha256`` is then a function of the records. A complete case set needs a
  journal sealed by its owner (brain plan B7, the CALL_ATTEMPT journal) or a case manifest bound
  in the criteria; neither exists yet, so every report is CASE_SET_UNQUALIFIED.
* Evidence. RETROSPECTIVE_REPLAY (past snapshots run after the fact: a model may remember later
  events) and FORWARD_SHADOW (the window opened after the criteria were bound, and every run was
  requested before its outcome could be known, that is before the end of its horizon window
  whatever later availability its label declares; a forward record asked later is MISLABELLED)
  are labelled apart in the criteria, and so in their hash and the report. A report carries its
  criteria and its ``ReportFlag`` set: TIMING_UNQUALIFIED and CLI_MAJOR_UNQUALIFIED always (as
  ``brain_calibration_cohort`` keeps them), REGISTRATION_UNQUALIFIED and CASE_SET_UNQUALIFIED
  always (the two boundaries above), REGISTERED_AFTER_WINDOW_OPENED for replay criteria bound
  after their evaluation window opened.
* Holdout. The labels of the cases, read only after the checks above: each referenced once
  (else UNREFERENCED, DUPLICATE or MISSING_LABEL), final at or before ``as_of_ms`` (FUTURE) and
  no earlier than the availability its records declare (EARLY). A holdout row holds label facts
  only. VOID and EXCLUDED_LATE labels are counted, never scored.
* Scores. Over the cases whose label is RESOLVED (a role that states probabilities). Each side
  is scored by ``brain_scoring.cell_score`` over its own runs on those cases: an answer as a
  FORECAST row, the brain's own ABSTAIN as a row at the climatology its records carry (brain
  plan C20), and a failed run (MALFORMED, UNGROUNDED, LATE, UNAVAILABLE) as a FAILED row, so
  ``availability`` and ``n_failed`` are brain_scoring's and a side that fails is seen failing; a
  side's means are over the cases it answered. The cases both sides answered (``pairs``) are
  paired: the per-case Brier (``brier3``, at 1E-9 as ``log_loss3`` is) and log loss
  (``log_loss3``) of the two sides go through ``diebold_mariano`` (``mean_diff`` is baseline
  minus candidate). That comparison is conditional on both sides answering. Its HAC lag is
  ``hac_lag`` of the horizon and the cadence counted in ROWS of the pooled series in (cycle,
  symbol) order, not per symbol as ``cell_score`` applies it: with several symbols in a cycle,
  or cases missing from the series (not answered by both, not RESOLVED), the Bartlett window
  spans fewer cycles than the horizon, so the long-run variance is understated and ``|stat|``
  overstated. A different lag needs a design decision. INSUFFICIENT_DATA when no case has a
  RESOLVED label.

Diagnostics only: no significance threshold, no winner, no promotion and no PnL claim; a report
is input to the governance of the learning plan (LE10, LE13), never a decision. Times are exchange
milliseconds as the caller recorded them; this module proves no clock relation (TIMING_UNQUALIFIED).
The order of the inputs never changes a byte of the report or its hash.

Owner document: the decision-quality requirements of 2026-10-19, row "paired prompt comparison"
    of 2026-10-22; the paired prompt-evaluation contract of the quality uplift of 2026-10-22
    (revision 2: record fields and comparison controls); the brain plan of 2026-10-15, tasks B3
    (scores) and C20 (ABSTAIN as climatology); the learning plan, LE10 (pre-registration hashed
    before the window opens; unpaired evidence is refused) and LE13 (governance, later).
Filled in: the early brain (decision-quality task DQ-PAIRED-EVAL, 2026-10-23), after Stage A.

Pure L0: no I/O, no clock, no randomness.
"""

import hashlib
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Context, Decimal, localcontext
from enum import StrEnum
from fractions import Fraction
from types import MappingProxyType
from typing import Annotated, Final, Literal, NoReturn, Self

from pydantic import Field, StrictInt, model_validator

from trader_domain.brain_catalog import FAMILY_OF, ProviderFamily, ProviderId, Role
from trader_domain.brain_ids import MAX_INT64, EpisodeId, LabelId, ModelId, RequestId, Sha256Hex
from trader_domain.brain_outputs import Triplet
from trader_domain.brain_pack import (
    HORIZONS_S,
    INSUFFICIENT_DATA,
    MAX_REVIEW_COUNT,
    ClassCounts,
    ExchMs,
    OutcomeClass,
    PackSymbol,
)
from trader_domain.brain_scoring import (
    DEFAULT_HALF_LIFE_DAYS,
    CellScore,
    Count,
    LossPoint,
    Probs,
    ScoreCell,
    ScoredForecast,
    ScoreKind,
    ScoreModel,
    Stat,
    brier3,
    cell_score,
    diebold_mariano,
    hac_lag,
    log_loss3,
    probs_of_counts,
    quantised,
)
from trader_domain.brain_targets import SECOND_MS, LabelStatus
from trader_domain.brain_wire import VersionText
from trader_domain.canonical_json import canonical_bytes, canonical_sha256

PAIRED_EVAL_SCHEMA_ID: Final = "brain.paired_eval.v1"
CRITERIA_SCHEMA_ID: Final = "brain.paired_criteria.v1"

_CTX: Final = Context(prec=50, rounding=ROUND_HALF_EVEN)

Total = Annotated[StrictInt, Field(ge=0)]
"""A sum of non-negative integers (milliseconds or tokens of many runs)."""
Bounded = Annotated[StrictInt, Field(ge=0, le=MAX_INT64)]


class EvidenceSource(StrEnum):
    """Where the runs come from: never the same evidence."""

    RETROSPECTIVE_REPLAY = "RETROSPECTIVE_REPLAY"
    """Past snapshots run after the fact: a model may remember later events."""
    FORWARD_SHADOW = "FORWARD_SHADOW"
    """Runs requested before their outcomes could be known (the end of each horizon window),
    in a window opened after the criteria were bound."""


class Variant(StrEnum):
    """The side of a case: the registered baseline card or the registered candidate card."""

    BASELINE = "BASELINE"
    CANDIDATE = "CANDIDATE"


class ValidatorOutcome(StrEnum):
    """Core's schema check of a response (NOT_CHECKED: no response in time)."""

    VALID = "VALID"
    MALFORMED = "MALFORMED"
    NOT_CHECKED = "NOT_CHECKED"


class GroundingOutcome(StrEnum):
    """Core's grounding check of a valid response (NOT_CHECKED: nothing valid to check)."""

    GROUNDED = "GROUNDED"
    UNGROUNDED = "UNGROUNDED"
    NOT_CHECKED = "NOT_CHECKED"


class RunOutcome(StrEnum):
    """What became of one run: an answer of its role, or why there is none. Every run is in
    exactly one class and each class is counted apart."""

    FORECAST = "FORECAST"
    """A forecast row with probabilities (FORECASTER, SCREENER)."""
    ABSTAIN = "ABSTAIN"
    """The brain's own ABSTAIN for the symbol (a forecaster or an advisor)."""
    ENTER = "ENTER"
    """The FINAL decision ENTER_LONG or ENTER_SHORT."""
    NO_TRADE = "NO_TRADE"
    """The FINAL decision NO_TRADE, or an advisor's NO_TRADE stance."""
    ADVICE = "ADVICE"
    """An advisor's LONG, SHORT or HOLD stance."""
    MALFORMED = "MALFORMED"
    """A response the validator refused."""
    UNGROUNDED = "UNGROUNDED"
    """A valid response the grounding check refused."""
    LATE = "LATE"
    """A response after the call's deadline: not used."""
    UNAVAILABLE = "UNAVAILABLE"
    """No response: provider unavailable, quota, failure."""


_FAILURES: Final = frozenset(
    {RunOutcome.MALFORMED, RunOutcome.UNGROUNDED, RunOutcome.LATE, RunOutcome.UNAVAILABLE}
)
_NO_RESPONSE_NEEDED: Final = frozenset({RunOutcome.LATE, RunOutcome.UNAVAILABLE})
_TRIPLET_OUTCOMES: Final = frozenset({RunOutcome.FORECAST, RunOutcome.ENTER, RunOutcome.NO_TRADE})
_ANSWERED: Final = (ValidatorOutcome.VALID, GroundingOutcome.GROUNDED)
_UNCHECKED: Final = (ValidatorOutcome.NOT_CHECKED, GroundingOutcome.NOT_CHECKED)
_CHECKS: Final[Mapping[RunOutcome, tuple[ValidatorOutcome, GroundingOutcome]]] = MappingProxyType(
    {
        RunOutcome.FORECAST: _ANSWERED,
        RunOutcome.ABSTAIN: _ANSWERED,
        RunOutcome.ENTER: _ANSWERED,
        RunOutcome.NO_TRADE: _ANSWERED,
        RunOutcome.ADVICE: _ANSWERED,
        RunOutcome.MALFORMED: (ValidatorOutcome.MALFORMED, GroundingOutcome.NOT_CHECKED),
        RunOutcome.UNGROUNDED: (ValidatorOutcome.VALID, GroundingOutcome.UNGROUNDED),
        RunOutcome.LATE: _UNCHECKED,
        RunOutcome.UNAVAILABLE: _UNCHECKED,
    }
)
"""The validator and grounding outcomes each run outcome has."""

_FORECAST_ANSWERS: Final = frozenset({RunOutcome.FORECAST, RunOutcome.ABSTAIN})
_ADVISOR_ANSWERS: Final = frozenset({RunOutcome.ADVICE, RunOutcome.NO_TRADE, RunOutcome.ABSTAIN})
ANSWERS_OF: Final[Mapping[Role, frozenset[RunOutcome]]] = MappingProxyType(
    {
        Role.FORECASTER: _FORECAST_ANSWERS,
        Role.SCREENER: _FORECAST_ANSWERS,
        Role.FINAL: frozenset({RunOutcome.ENTER, RunOutcome.NO_TRADE}),
        Role.BULL: _ADVISOR_ANSWERS,
        Role.BEAR: _ADVISOR_ANSWERS,
        Role.RISK: _ADVISOR_ANSWERS,
        Role.PORTFOLIO: _ADVISOR_ANSWERS,
    }
)
"""The answers of each role (``brain.forecast.v1``, ``brain.decision.v1``, ``brain.advisor.v1``)."""
PROBABILITY_ROLES: Final = frozenset({Role.FORECASTER, Role.SCREENER, Role.FINAL})
"""The roles whose answers state a probability triplet, and so have a label to be scored by."""

_PINNED: Final = (
    "provider_id",
    "provider_family",
    "model_id",
    "pinned_cli_version",
    "role",
    "horizon_s",
    "charter_sha256",
    "project_context_sha256",
)
"""The controls every record shares with the criteria."""
_PAIRED: Final = (
    "symbol",
    "as_of_ms",
    "pack_sha256",
    "non_card_request_bytes_sha256",
    "calibration_snapshot_ref",
    "routing_snapshot_ref",
    "climatology",
    "label_available_after_ms",
    "later_label_ref",
)
"""The keys the two runs of a case share besides the episode, the role and the horizon."""


class PairedRefusal(StrEnum):
    """Why an input was refused."""

    INPUT = "INPUT"
    CRITERIA = "CRITERIA"
    OPEN_WINDOW = "OPEN_WINDOW"
    OFF_CRITERIA = "OFF_CRITERIA"
    WINDOW = "WINDOW"
    MISLABELLED = "MISLABELLED"
    DUPLICATE = "DUPLICATE"
    DROPPED = "DROPPED"
    UNATTEMPTED = "UNATTEMPTED"
    UNPAIRED = "UNPAIRED"
    MISMATCH = "MISMATCH"
    UNREFERENCED = "UNREFERENCED"
    FUTURE = "FUTURE"
    EARLY = "EARLY"
    MISSING_LABEL = "MISSING_LABEL"


class PairedInput(StrEnum):
    """The input a refused item is in."""

    RECORDS = "RECORDS"
    """``records``: a run, or a case (at the later position of its two runs)."""
    ATTEMPTS = "ATTEMPTS"
    """``attempts``: a journal entry."""
    HOLDOUT = "HOLDOUT"
    """``holdout``: a label row."""


RefusedItem = tuple[PairedInput, int]
"""A refused item: its input and its position in that input."""


class PairedEvalError(ValueError):
    """A fixed refusal: its code and, for an item, its input (``source``) and its position in
    that input; both None for an argument. No content of a record or a label is included."""

    __slots__ = ("code", "position", "source")

    def __init__(self, code: PairedRefusal, item: RefusedItem | None = None) -> None:
        self.code = code
        self.source = None if item is None else item[0]
        self.position = None if item is None else item[1]
        where = "" if item is None else f" at {item[0].value.lower()} item {item[1]}"
        super().__init__(f"paired evaluation refused: {code.value}{where}")


def _refuse(code: PairedRefusal, item: RefusedItem | None = None) -> NoReturn:
    raise PairedEvalError(code, item)


def _record(position: int) -> RefusedItem:
    return PairedInput.RECORDS, position


# --- the criteria -------------------------------------------------------------------------------


class TimeWindow(ScoreModel):
    """A half-open window ``[start_ms, end_ms)`` of exchange milliseconds."""

    start_ms: ExchMs
    end_ms: ExchMs

    @model_validator(mode="after")
    def _ordered(self) -> Self:
        if self.end_ms <= self.start_ms:
            raise ValueError("a window ends after it starts")
        return self

    def holds(self, ms: int) -> bool:
        """True when ``ms`` is in the window."""
        return self.start_ms <= ms < self.end_ms


class PairedCriteria(ScoreModel):
    """The pre-registered comparison: the pinned controls, the two registered role cards, the
    evidence source and the separated windows. Hash: ``sha256()``, bound at ``registered_ms``."""

    schema_id: Literal["brain.paired_criteria.v1"] = CRITERIA_SCHEMA_ID
    registered_ms: ExchMs
    evidence: EvidenceSource
    role: Role
    horizon_s: StrictInt
    cadence_s: Annotated[StrictInt, Field(ge=1, le=MAX_INT64)]
    provider_id: ProviderId
    provider_family: ProviderFamily
    model_id: ModelId
    pinned_cli_version: VersionText
    cli_major: Bounded
    charter_sha256: Sha256Hex
    project_context_sha256: Sha256Hex
    baseline_card_sha256: Sha256Hex
    candidate_card_sha256: Sha256Hex
    selection: TimeWindow
    evaluation: TimeWindow

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.horizon_s not in HORIZONS_S:
            raise ValueError(f"horizon_s is one of {HORIZONS_S}")
        if FAMILY_OF[self.provider_id] is not self.provider_family:
            raise ValueError("provider_family is the family of provider_id")
        if self.baseline_card_sha256 == self.candidate_card_sha256:
            raise ValueError("the two registered role cards differ")
        selected = self.selection.end_ms + self.horizon_s * SECOND_MS
        if selected > self.evaluation.start_ms:
            raise ValueError("every selection label is final before the evaluation window opens")
        if selected > self.registered_ms:
            raise ValueError("every selection label is final before the criteria are bound")
        if (
            self.evidence is EvidenceSource.FORWARD_SHADOW
            and self.registered_ms > self.evaluation.start_ms
        ):
            raise ValueError("forward shadow evidence opens its window after the criteria")
        return self

    def canonical(self) -> bytes:
        """The canonical JSON bytes of the criteria."""
        return canonical_bytes(self.model_dump(mode="python"))

    def sha256(self) -> str:
        """The SHA-256 of ``canonical()``: the hash registered before any holdout row is read."""
        return hashlib.sha256(self.canonical()).hexdigest()

    @property
    def closed_ms(self) -> int:
        """The first time the window is evaluated: the criteria bound and every label of the
        evaluation window final."""
        return max(self.registered_ms, self.evaluation.end_ms + self.horizon_s * SECOND_MS)

    def on_grid(self, as_of_ms: int) -> bool:
        """True when ``as_of_ms`` is a case time of the evaluation window: in it, on its grid."""
        start = self.evaluation.start_ms
        return (
            self.evaluation.holds(as_of_ms)
            and (as_of_ms - start) % (self.cadence_s * SECOND_MS) == 0
        )

    def variant_of(self, card_sha256: str) -> Variant | None:
        """The side a role card is registered as, or None for an unregistered card."""
        if card_sha256 == self.baseline_card_sha256:
            return Variant.BASELINE
        if card_sha256 == self.candidate_card_sha256:
            return Variant.CANDIDATE
        return None


class ReportFlag(StrEnum):
    """What a report cannot vouch for, shown on every report it applies to."""

    TIMING_UNQUALIFIED = "TIMING_UNQUALIFIED"
    """Every time is the caller's exchange milliseconds: no Clock/UTC relation is proven."""
    CLI_MAJOR_UNQUALIFIED = "CLI_MAJOR_UNQUALIFIED"
    """``cli_major`` is the criteria's declaration: nothing ties it to ``pinned_cli_version`` or
    proves that the runs used that CLI."""
    REGISTRATION_UNQUALIFIED = "REGISTRATION_UNQUALIFIED"
    """``registered_sha256`` and ``registered_ms`` are the caller's: no sealed pre-registration
    store (learning plan LE10, LE13) proves the hash was registered then, before any label."""
    CASE_SET_UNQUALIFIED = "CASE_SET_UNQUALIFIED"
    """The attempt journal is the caller's: a case removed whole, with both runs, their journal
    entries and its label, is not detected (no sealed B7 CALL_ATTEMPT journal or case manifest)."""
    REGISTERED_AFTER_WINDOW_OPENED = "REGISTERED_AFTER_WINDOW_OPENED"
    """The criteria were bound after their evaluation window opened (retrospective replay only):
    labels of the window could be public by then."""


def report_flags(criteria: PairedCriteria) -> tuple[ReportFlag, ...]:
    """The flags of every report under ``criteria``, in the order of ``ReportFlag``."""
    late = criteria.registered_ms > criteria.evaluation.start_ms
    return tuple(
        flag for flag in ReportFlag if flag is not ReportFlag.REGISTERED_AFTER_WINDOW_OPENED or late
    )


# --- the inputs ---------------------------------------------------------------------------------


class PairedRecord(ScoreModel):
    """One run of one card on one case: immutable input and response facts, and its outcome.
    ``climatology`` is the class count of the case's pack (pre-outcome, one for both cards), the
    forecast an ABSTAIN is scored as (brain plan C20): given by a role that states probabilities,
    and only by it."""

    episode_id: EpisodeId
    symbol: PackSymbol
    horizon_s: StrictInt
    as_of_ms: ExchMs
    provider_id: ProviderId
    provider_family: ProviderFamily
    model_id: ModelId
    pinned_cli_version: VersionText
    role: Role
    charter_sha256: Sha256Hex
    role_card_sha256: Sha256Hex
    pack_sha256: Sha256Hex
    exact_role_visible_request_bytes_sha256: Sha256Hex
    non_card_request_bytes_sha256: Sha256Hex
    project_context_sha256: Sha256Hex
    calibration_snapshot_ref: Sha256Hex | None
    routing_snapshot_ref: Sha256Hex | None
    climatology: ClassCounts | None
    request_id: RequestId
    requested_ms: ExchMs
    response_sha256: Sha256Hex | None
    validator_outcome: ValidatorOutcome
    grounding_outcome: GroundingOutcome
    outcome: RunOutcome
    triplet: Triplet | None
    latency_ms: Bounded | None
    usage_estimate: Bounded | None
    label_available_after_ms: ExchMs
    later_label_ref: LabelId | None
    score_ref: Sha256Hex | None

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.horizon_s not in HORIZONS_S:
            raise ValueError(f"horizon_s is one of {HORIZONS_S}")
        if FAMILY_OF[self.provider_id] is not self.provider_family:
            raise ValueError("provider_family is the family of provider_id")
        if self.requested_ms < self.as_of_ms:
            raise ValueError("a run is requested at or after its snapshot")
        if self.label_available_after_ms < self.as_of_ms + self.horizon_s * SECOND_MS:
            raise ValueError("a label is available only after its window ends")
        self._outcome_holds()
        self._answer_holds()
        return self

    def _outcome_holds(self) -> None:
        if (self.validator_outcome, self.grounding_outcome) != _CHECKS[self.outcome]:
            raise ValueError("validator_outcome and grounding_outcome are those of the outcome")
        if self.outcome is RunOutcome.UNAVAILABLE and self.response_sha256 is not None:
            raise ValueError("an UNAVAILABLE run has no response")
        if self.outcome not in _NO_RESPONSE_NEEDED and self.response_sha256 is None:
            raise ValueError("a checked run names its response")

    def _answer_holds(self) -> None:
        if self.outcome not in _FAILURES and self.outcome not in ANSWERS_OF[self.role]:
            raise ValueError("the outcome is not an answer of this role")
        stated = self.role in PROBABILITY_ROLES
        if (self.triplet is not None) != (stated and self.outcome in _TRIPLET_OUTCOMES):
            raise ValueError("a triplet is given for an answer that states one, and only for it")
        if (self.later_label_ref is not None) != stated:
            raise ValueError("a role that states probabilities names its label; an advisor none")
        if (self.climatology is not None) != stated:
            raise ValueError("a role stating probabilities names its climatology; an advisor none")

    @property
    def scored(self) -> bool:
        """True when the run enters a score: an answer of a role that states probabilities."""
        return self.role in PROBABILITY_ROLES and self.outcome not in _FAILURES

    @property
    def asked_after_label(self) -> bool:
        """True when the run was requested once its outcome could be known: at or after the end
        of its horizon window, whatever later availability its label declares."""
        return self.requested_ms >= self.as_of_ms + self.horizon_s * SECOND_MS


class RunAttempt(ScoreModel):
    """One case a call asks about, journaled before the call: a run that failed is in it.
    ``request_id`` is the run's first call (a repair, attempt 1, is part of the same run)."""

    role_card_sha256: Sha256Hex
    episode_id: EpisodeId
    request_id: RequestId


class HoldoutLabel(ScoreModel):
    """The label of one case, held out until the criteria are bound: label facts only (the
    climatology an ABSTAIN is scored at is the case's, carried by its records)."""

    label_id: LabelId
    status: LabelStatus
    outcome: OutcomeClass | None
    resolved_ms: ExchMs

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.status is LabelStatus.PENDING:
            raise ValueError("a PENDING label is never a holdout row (labels are never partial)")
        if (self.status is LabelStatus.RESOLVED) != (self.outcome is not None):
            raise ValueError("an outcome is given for a RESOLVED label and only for it")
        return self


# --- the report ---------------------------------------------------------------------------------


class SideReport(ScoreModel):
    """The runs of one card: each outcome counted apart (one field per ``RunOutcome``, its name
    in lower case), the runs requested once their outcome could be known (at or after the end of
    their horizon window: ``asked_after_label``), latency and usage."""

    role_card_sha256: Sha256Hex
    runs: Count
    forecast: Count
    abstain: Count
    enter: Count
    no_trade: Count
    advice: Count
    malformed: Count
    ungrounded: Count
    late: Count
    unavailable: Count
    asked_after_label: Count
    latency_n: Count
    latency_ms_total: Total
    usage_n: Count
    usage_estimate_total: Total

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if sum(self.count(outcome) for outcome in RunOutcome) != self.runs:
            raise ValueError("every run is counted in exactly one outcome")
        if max(self.asked_after_label, self.latency_n, self.usage_n) > self.runs:
            raise ValueError("a count of runs is at most runs")
        return self

    def count(self, outcome: RunOutcome) -> int:
        """The runs of ``outcome``."""
        value: int = getattr(self, outcome.value.lower())
        return value


class PairOutcome(ScoreModel):
    """How many cases had this outcome on the baseline side and that one on the candidate side."""

    baseline: RunOutcome
    candidate: RunOutcome
    n: Annotated[Count, Field(ge=1)]


class LabelCounts(ScoreModel):
    """The labels of the cases; ``unlabelled`` are the cases of an advisor role (no triplet)."""

    resolved: Count
    void: Count
    excluded_late: Count
    unlabelled: Count

    @property
    def total(self) -> int:
        """Every case, once."""
        return self.resolved + self.void + self.excluded_late + self.unlabelled


class PairedLoss(ScoreModel):
    """``brain_scoring.diebold_mariano`` of one loss over the cases both sides answered, baseline
    against candidate: ``mean_diff`` is baseline minus candidate, ``stat`` is positive when the
    candidate loses less. The HAC lag is ``hac_lag`` of the cell counted in rows of the pooled
    (cycle, symbol) series, not per symbol: with several symbols in a cycle, or gaps in the
    series, it spans fewer cycles than the horizon and ``|stat|`` is overstated. Reported as is;
    nothing here reads it against a threshold."""

    n: Annotated[Count, Field(ge=2)]
    mean_diff: Stat
    stat: Stat


def _answered(score: CellScore) -> int:
    return score.n_forecast + score.n_abstain


def _rows(score: CellScore) -> int:
    return score.n_forecast + score.n_abstain + score.n_failed


class ForecastComparison(ScoreModel):
    """The cases with a RESOLVED label. Each side is ``cell_score`` of its own runs on them (a
    failed run a FAILED row: ``availability`` and ``n_failed`` are brain_scoring's; the means are
    over the cases the side answered). ``pairs`` are the cases both sides answered, the only
    cases the paired tests compare: conditional on both sides answering."""

    pairs: Count
    baseline: CellScore
    candidate: CellScore
    brier: PairedLoss | None
    log_loss: PairedLoss | None

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        first, second = self.baseline, self.candidate
        if any(side.n_void or side.n_late for side in (first, second)):
            raise ValueError("each side is scored over its runs on the RESOLVED cases")
        cases = _rows(first)
        if not cases or _rows(second) != cases:
            raise ValueError("both sides are scored over the same RESOLVED cases, one run each")
        least = _answered(first) + _answered(second) - cases
        if not least <= self.pairs <= min(_answered(first), _answered(second)):
            raise ValueError("the pairs are the cases both sides answered")
        if (first.cell, first.as_of_ms, first.cadence_s, first.half_life_days) != (
            second.cell,
            second.as_of_ms,
            second.cadence_s,
            second.half_life_days,
        ):
            raise ValueError("both sides are scored alike")
        if any(test is not None and test.n != self.pairs for test in (self.brier, self.log_loss)):
            raise ValueError("the paired tests pair the cases both sides answered")
        return self


def _rank(outcome: RunOutcome) -> int:
    return tuple(RunOutcome).index(outcome)


def _cell(criteria: PairedCriteria) -> ScoreCell:
    """The score cell of the criteria: both sides are scored in it."""
    return ScoreCell(
        provider=criteria.provider_id,
        model_id=criteria.model_id,
        cli_major=criteria.cli_major,
        role=criteria.role,
        horizon_s=criteria.horizon_s,
    )


class PairedReport(ScoreModel):
    """The paired comparison at ``as_of_ms`` under ``criteria``: diagnostics only, with what it
    cannot vouch for in ``flags``. Hash: ``sha256()``."""

    schema_id: Literal["brain.paired_eval.v1"] = PAIRED_EVAL_SCHEMA_ID
    criteria: PairedCriteria
    criteria_sha256: Sha256Hex
    evidence: EvidenceSource
    flags: tuple[ReportFlag, ...]
    as_of_ms: ExchMs
    records_sha256: Sha256Hex
    attempts_sha256: Sha256Hex
    holdout_sha256: Sha256Hex
    cases: Count
    baseline: SideReport
    candidate: SideReport
    pairs: tuple[PairOutcome, ...]
    labels: LabelCounts
    scores: ForecastComparison | Literal["INSUFFICIENT_DATA"]

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        target = self.criteria
        if (self.criteria_sha256, self.evidence, self.flags) != (
            target.sha256(),
            target.evidence,
            report_flags(target),
        ):
            raise ValueError("the report names its criteria, their evidence and their flags")
        if self.as_of_ms < target.closed_ms:
            raise ValueError("a report is made once its criteria are bound and its window closed")
        cards = (self.baseline.role_card_sha256, self.candidate.role_card_sha256)
        if cards != (target.baseline_card_sha256, target.candidate_card_sha256):
            raise ValueError("the two sides are the two registered cards")
        if not self.baseline.runs == self.candidate.runs == self.labels.total == self.cases:
            raise ValueError("each side has one run, and one label count, per case")
        if self.labels.unlabelled != (0 if target.role in PROBABILITY_ROLES else self.cases):
            raise ValueError("a case has a label exactly when its role states probabilities")
        self._pairs_hold()
        if self.evidence is EvidenceSource.FORWARD_SHADOW and (
            self.baseline.asked_after_label or self.candidate.asked_after_label
        ):
            raise ValueError("forward shadow runs are requested before their outcomes")
        self._scores_hold()
        return self

    def _scores_hold(self) -> None:
        scores = self.scores
        if not isinstance(scores, ForecastComparison):
            if self.labels.resolved:
                raise ValueError("a report with a RESOLVED case has scores")
            return
        if _rows(scores.baseline) != self.labels.resolved or scores.baseline.as_of_ms != (
            self.as_of_ms
        ):
            raise ValueError("the sides are scored over the RESOLVED cases, at as_of_ms")
        target = self.criteria
        if (scores.baseline.cell, scores.baseline.cadence_s, scores.baseline.half_life_days) != (
            _cell(target),
            target.cadence_s,
            DEFAULT_HALF_LIFE_DAYS,
        ):
            raise ValueError("the sides are scored in the cell and at the cadence of the criteria")
        for score, side in ((scores.baseline, self.baseline), (scores.candidate, self.candidate)):
            if score.n_failed > sum(side.count(outcome) for outcome in _FAILURES):
                raise ValueError("a FAILED row is a failed run of its side")

    def _pairs_hold(self) -> None:
        keys = [(_rank(pair.baseline), _rank(pair.candidate)) for pair in self.pairs]
        if keys != sorted(set(keys)):
            raise ValueError("pairs are in strictly increasing order of their outcomes")
        for outcome in RunOutcome:
            baseline = sum(pair.n for pair in self.pairs if pair.baseline is outcome)
            candidate = sum(pair.n for pair in self.pairs if pair.candidate is outcome)
            if (baseline, candidate) != (
                self.baseline.count(outcome),
                self.candidate.count(outcome),
            ):
                raise ValueError("the pairs hold the outcomes of both sides")

    def canonical(self) -> bytes:
        """The canonical JSON bytes of the report."""
        return canonical_bytes(self.model_dump(mode="python"))

    def sha256(self) -> str:
        """The SHA-256 of ``canonical()``: the same inputs in any order give one hash."""
        return hashlib.sha256(self.canonical()).hexdigest()


# --- checking the inputs ------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class _Run:
    """A record with its position in the input and its side (internal)."""

    position: int
    variant: Variant
    record: PairedRecord


@dataclass(frozen=True, slots=True)
class _Case:
    """The two runs of one episode (internal); ``key`` holds the keys they share."""

    baseline: _Run
    candidate: _Run

    @property
    def key(self) -> PairedRecord:
        """The record whose pairing keys both runs share."""
        return self.baseline.record

    @property
    def position(self) -> int:
        """The later position of its two runs."""
        return max(self.baseline.position, self.candidate.position)


def _in_range(value: object, low: int) -> bool:
    return type(value) is int and low <= value <= MAX_INT64


def _sized(value: object) -> None:
    if isinstance(value, str | bytes) or not isinstance(value, Sequence):
        _refuse(PairedRefusal.INPUT)
    if len(value) > MAX_REVIEW_COUNT:
        _refuse(PairedRefusal.INPUT)


def _bound(criteria: PairedCriteria, registered_sha256: str, as_of_ms: int) -> None:
    """The criteria are the registered ones, bound by ``as_of_ms``, with their window closed."""
    if type(criteria) is not PairedCriteria or not _in_range(as_of_ms, 0):
        _refuse(PairedRefusal.INPUT)
    if type(registered_sha256) is not str or registered_sha256 != criteria.sha256():
        _refuse(PairedRefusal.CRITERIA)
    if as_of_ms < criteria.registered_ms:
        _refuse(PairedRefusal.CRITERIA)
    if as_of_ms < criteria.closed_ms:
        _refuse(PairedRefusal.OPEN_WINDOW)


def _run(criteria: PairedCriteria, position: int, record: PairedRecord, as_of_ms: int) -> _Run:
    item = _record(position)
    if type(record) is not PairedRecord:
        _refuse(PairedRefusal.INPUT, item)
    variant = criteria.variant_of(record.role_card_sha256)
    if variant is None or any(getattr(record, name) != getattr(criteria, name) for name in _PINNED):
        _refuse(PairedRefusal.OFF_CRITERIA, item)
    if not criteria.on_grid(record.as_of_ms):
        _refuse(PairedRefusal.WINDOW, item)
    if record.requested_ms + (record.latency_ms or 0) > as_of_ms:
        _refuse(PairedRefusal.FUTURE, item)
    if criteria.evidence is EvidenceSource.FORWARD_SHADOW and record.asked_after_label:
        _refuse(PairedRefusal.MISLABELLED, item)
    return _Run(position, variant, record)


def _runs(
    criteria: PairedCriteria, records: Sequence[PairedRecord], as_of_ms: int
) -> dict[tuple[Variant, str], _Run]:
    """Each record by (side, episode), each once."""
    _sized(records)
    runs: dict[tuple[Variant, str], _Run] = {}
    for position, record in enumerate(records):
        run = _run(criteria, position, record, as_of_ms)
        key = (run.variant, record.episode_id)
        if key in runs:
            _refuse(PairedRefusal.DUPLICATE, _record(position))
        runs[key] = run
    return runs


def _journal(
    criteria: PairedCriteria, runs: Mapping[tuple[Variant, str], _Run], attempts: Sequence[object]
) -> None:
    """The attempt journal and the records match one to one on (side, episode, request)."""
    _sized(attempts)
    by_run = {(side, episode, run.record.request_id): run for (side, episode), run in runs.items()}
    seen: set[tuple[Variant, str, str]] = set()
    for position, attempt in enumerate(attempts):
        item = (PairedInput.ATTEMPTS, position)
        if type(attempt) is not RunAttempt:
            _refuse(PairedRefusal.INPUT, item)
        variant = criteria.variant_of(attempt.role_card_sha256)
        if variant is None:
            _refuse(PairedRefusal.OFF_CRITERIA, item)
        key = (variant, attempt.episode_id, attempt.request_id)
        if key in seen:
            _refuse(PairedRefusal.DUPLICATE, item)
        if key not in by_run:
            _refuse(PairedRefusal.DROPPED, item)
        seen.add(key)
    unattempted = [run.position for key, run in by_run.items() if key not in seen]
    if unattempted:
        _refuse(PairedRefusal.UNATTEMPTED, _record(min(unattempted)))


def _cases(runs: Mapping[tuple[Variant, str], _Run]) -> tuple[_Case, ...]:
    """The cases in order of their episode. Every episode has both runs with equal keys (else
    the first fault in input order: the lone run UNPAIRED, the case MISMATCH); then each slot and
    label is of one case (else the first case in input order to repeat one is DUPLICATE)."""
    episodes: dict[str, dict[Variant, _Run]] = {}
    for (variant, episode), run in runs.items():
        episodes.setdefault(episode, {})[variant] = run
    cases: list[_Case] = []
    faults: list[tuple[int, PairedRefusal]] = []
    for episode in sorted(episodes):
        sides = episodes[episode]
        if len(sides) < len(Variant):
            (lone,) = sides.values()
            faults.append((lone.position, PairedRefusal.UNPAIRED))
            continue
        case = _Case(sides[Variant.BASELINE], sides[Variant.CANDIDATE])
        first, second = case.baseline.record, case.candidate.record
        if any(getattr(first, name) != getattr(second, name) for name in _PAIRED):
            faults.append((case.position, PairedRefusal.MISMATCH))
        cases.append(case)
    if faults:
        position, code = min(faults)
        _refuse(code, _record(position))
    slots: set[tuple[int, str]] = set()
    labels: set[str] = set()
    for case in sorted(cases, key=lambda item: item.position):
        slot = (case.key.as_of_ms, case.key.symbol)
        label = case.key.later_label_ref
        if slot in slots or label in labels:
            _refuse(PairedRefusal.DUPLICATE, _record(case.position))
        slots.add(slot)
        if label is not None:
            labels.add(label)
    return tuple(cases)


def _holdout(
    cases: Sequence[_Case], holdout: Sequence[object], as_of_ms: int
) -> dict[str, HoldoutLabel]:
    """The label of every labelled case, final between its availability and ``as_of_ms``."""
    _sized(holdout)
    wanted = {case.key.later_label_ref: case for case in cases if case.key.later_label_ref}
    labels: dict[str, HoldoutLabel] = {}
    for position, label in enumerate(holdout):
        item = (PairedInput.HOLDOUT, position)
        if type(label) is not HoldoutLabel:
            _refuse(PairedRefusal.INPUT, item)
        if label.label_id in labels:
            _refuse(PairedRefusal.DUPLICATE, item)
        case = wanted.get(label.label_id)
        if case is None:
            _refuse(PairedRefusal.UNREFERENCED, item)
        if label.resolved_ms > as_of_ms:
            _refuse(PairedRefusal.FUTURE, item)
        if label.resolved_ms < case.key.label_available_after_ms:
            _refuse(PairedRefusal.EARLY, item)
        labels[label.label_id] = label
    missing = [case.position for ref, case in wanted.items() if ref not in labels]
    if missing:
        _refuse(PairedRefusal.MISSING_LABEL, _record(min(missing)))
    return labels


# --- the report ---------------------------------------------------------------------------------


def _side(card: str, records: Sequence[PairedRecord]) -> SideReport:
    outcomes = Counter(record.outcome for record in records)
    latencies = [record.latency_ms for record in records if record.latency_ms is not None]
    usages = [record.usage_estimate for record in records if record.usage_estimate is not None]
    return SideReport(
        role_card_sha256=card,
        runs=len(records),
        **{outcome.value.lower(): outcomes[outcome] for outcome in RunOutcome},
        asked_after_label=sum(1 for record in records if record.asked_after_label),
        latency_n=len(latencies),
        latency_ms_total=sum(latencies),
        usage_n=len(usages),
        usage_estimate_total=sum(usages),
    )


def _pairs(cases: Sequence[_Case]) -> tuple[PairOutcome, ...]:
    table = Counter((case.baseline.record.outcome, case.candidate.record.outcome) for case in cases)
    return tuple(
        PairOutcome(baseline=baseline, candidate=candidate, n=table[(baseline, candidate)])
        for baseline, candidate in sorted(table, key=lambda key: (_rank(key[0]), _rank(key[1])))
    )


def _label_counts(cases: Sequence[_Case], labels: Mapping[str, HoldoutLabel]) -> LabelCounts:
    statuses = Counter(
        None if case.key.later_label_ref is None else labels[case.key.later_label_ref].status
        for case in cases
    )
    return LabelCounts(
        resolved=statuses[LabelStatus.RESOLVED],
        void=statuses[LabelStatus.VOID],
        excluded_late=statuses[LabelStatus.EXCLUDED_LATE],
        unlabelled=statuses[None],
    )


def _decimal(value: Fraction) -> Decimal:
    with localcontext(_CTX):
        return Decimal(value.numerator) / Decimal(value.denominator)


def _row(
    record: PairedRecord, label: HoldoutLabel, outcome: OutcomeClass, clim: Probs
) -> ScoredForecast:
    """One side's run on a RESOLVED case: an answer (ABSTAIN as C20) or a FAILED row."""
    triplet = record.triplet
    if not record.scored:
        kind = ScoreKind.FAILED
    elif triplet is None:
        kind = ScoreKind.ABSTAIN
    else:
        kind = ScoreKind.FORECAST
    return ScoredForecast(
        cycle_ms=record.as_of_ms,
        symbol=record.symbol,
        kind=kind,
        label=label.status,
        resolved_ms=label.resolved_ms,
        probs=None if triplet is None else triplet.probabilities(),
        clim=clim,
        outcome=outcome,
    )


@dataclass(frozen=True, slots=True)
class _Side:
    """One side's rows on the RESOLVED cases and its losses on the paired ones (internal)."""

    rows: list[ScoredForecast]
    brier: list[LossPoint]
    log_loss: list[LossPoint]

    def add(self, row: ScoredForecast, outcome: OutcomeClass, *, paired: bool) -> None:
        self.rows.append(row)
        if paired:
            probs: Probs = row.effective_probs
            point = (row.cycle_ms, row.symbol)
            self.brier.append(LossPoint(*point, quantised(_decimal(brier3(probs, outcome)))))
            self.log_loss.append(LossPoint(*point, log_loss3(probs, outcome)))


def _paired(
    baseline: Sequence[LossPoint], candidate: Sequence[LossPoint], lag: int
) -> PairedLoss | None:
    test = diebold_mariano(baseline, candidate, lag)
    if test is None:
        return None
    return PairedLoss(n=test.n, mean_diff=test.mean_diff, stat=test.stat)


def _scores(
    criteria: PairedCriteria,
    cases: Sequence[_Case],
    labels: Mapping[str, HoldoutLabel],
    as_of_ms: int,
) -> ForecastComparison | Literal["INSUFFICIENT_DATA"]:
    """Each side over its runs on the RESOLVED cases; the cases both answered paired."""
    sides = {variant: _Side([], [], []) for variant in Variant}
    pairs = 0
    for case in cases:
        ref, climatology = case.key.later_label_ref, case.key.climatology
        if ref is None or climatology is None:  # an advisor case: no label, no climatology
            continue
        label = labels[ref]
        if label.outcome is None:  # VOID or EXCLUDED_LATE
            continue
        runs = (
            (Variant.BASELINE, case.baseline.record),
            (Variant.CANDIDATE, case.candidate.record),
        )
        paired = all(record.scored for _, record in runs)
        if paired:
            pairs += 1
        clim = probs_of_counts(climatology)
        for variant, record in runs:
            row = _row(record, label, label.outcome, clim)
            sides[variant].add(row, label.outcome, paired=paired)
    baseline, candidate = sides[Variant.BASELINE], sides[Variant.CANDIDATE]
    if not baseline.rows:
        return INSUFFICIENT_DATA
    cell = _cell(criteria)
    lag = hac_lag(criteria.horizon_s, criteria.cadence_s)
    return ForecastComparison(
        pairs=pairs,
        baseline=cell_score(cell, baseline.rows, as_of_ms=as_of_ms, cadence_s=criteria.cadence_s),
        candidate=cell_score(cell, candidate.rows, as_of_ms=as_of_ms, cadence_s=criteria.cadence_s),
        brier=_paired(baseline.brier, candidate.brier, lag),
        log_loss=_paired(baseline.log_loss, candidate.log_loss, lag),
    )


def _variant_rank(variant: Variant) -> int:
    return tuple(Variant).index(variant)


def _hashes(
    runs: Mapping[tuple[Variant, str], _Run],
    attempts: Sequence[RunAttempt],
    labels: Mapping[str, HoldoutLabel],
) -> tuple[str, str, str]:
    """The hashes of the sorted records, attempts and holdout rows: every field of each."""
    ordered = sorted(
        runs.values(), key=lambda run: (run.record.episode_id, _variant_rank(run.variant))
    )
    journal = sorted(
        attempts, key=lambda item: (item.role_card_sha256, item.episode_id, item.request_id)
    )
    return (
        canonical_sha256(tuple(run.record.model_dump(mode="python") for run in ordered)),
        canonical_sha256(tuple(item.model_dump(mode="python") for item in journal)),
        canonical_sha256(
            tuple(labels[label_id].model_dump(mode="python") for label_id in sorted(labels))
        ),
    )


def evaluate_paired(
    criteria: PairedCriteria,
    *,
    registered_sha256: str,
    records: Sequence[PairedRecord],
    attempts: Sequence[RunAttempt],
    holdout: Sequence[HoldoutLabel],
    as_of_ms: int,
) -> PairedReport:
    """The paired comparison of the two registered cards over ``records``, diagnostics only.

    ``registered_sha256`` is the hash of the criteria as registered before the evaluation window
    (``PairedCriteria.sha256()`` at ``registered_ms``; the caller attests it, see the module
    docstring); ``attempts`` is the attempt journal of the runs (the caller's: a case removed whole
    with its entries is not detected); ``holdout`` the labels of the cases, read only once
    everything else is checked.

    Raises:
        PairedEvalError: CRITERIA (the criteria are not the registered ones, or ``as_of_ms`` is
            before they were bound; the holdout is not read), OPEN_WINDOW (a label of the window
            can still be pending), OFF_CRITERIA, WINDOW, FUTURE, MISLABELLED, DUPLICATE, DROPPED,
            UNATTEMPTED, UNPAIRED, MISMATCH, UNREFERENCED, EARLY, MISSING_LABEL (see the module
            docstring), or INPUT (a wrong type, range or size). Its ``source`` and ``position``
            name the refused item (``PairedInput``), both None for an argument.
    """
    _bound(criteria, registered_sha256, as_of_ms)
    runs = _runs(criteria, records, as_of_ms)
    _journal(criteria, runs, attempts)
    cases = _cases(runs)
    labels = _holdout(cases, holdout, as_of_ms)
    sides = {
        variant: [runs[key].record for key in sorted(runs) if key[0] is variant]
        for variant in Variant
    }
    records_sha256, attempts_sha256, holdout_sha256 = _hashes(runs, attempts, labels)
    return PairedReport(
        criteria=criteria,
        criteria_sha256=criteria.sha256(),
        evidence=criteria.evidence,
        flags=report_flags(criteria),
        as_of_ms=as_of_ms,
        records_sha256=records_sha256,
        attempts_sha256=attempts_sha256,
        holdout_sha256=holdout_sha256,
        cases=len(cases),
        baseline=_side(criteria.baseline_card_sha256, sides[Variant.BASELINE]),
        candidate=_side(criteria.candidate_card_sha256, sides[Variant.CANDIDATE]),
        pairs=_pairs(cases),
        labels=_label_counts(cases, labels),
        scores=_scores(criteria, cases, labels, as_of_ms),
    )
