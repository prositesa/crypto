"""The proposal model of the self-improvement pipeline: SIProposal v1 and its closed enums, the
change classes and flags, the verdict outcomes, measurability and the priority score (L0).

Owner document: the self-improvement and safe-box plan (.cache/si-design/PLAN.md), task SI11
    ("from si_model: SIProposal, EvidenceRef, ProposalKind, ChangeClass, Flag, Outcome
    (VOID_PAUSED and UNMEASURED included), priority_score, measurability_n(sigma, mde,
    paired)"; pure functions, Decimal, no clock), with section 4.9 (classes and flags), 4.10 F3
    (measurability), 4.10.1 (SIProposal v1), 4.11 to 4.13 (the outcome words) and 4.16 (tiers
    and the score).
Filled in: the self-improvement pipeline, task SI11 (after SI0; worktree-eligible). The safe box
    keeps its own copies of these enums (task SI12, with a parity test).

What is fixed here (the plan's words, then the decisions taken):

* The enums are the plan's closed lists verbatim: ``ProposalSource``, ``ProposalKind`` and
  ``EvidenceKind`` (4.10.1), ``ChangeClass`` (4.9, in ``CLASS_ORDER`` from lowest to highest:
  "the highest class wins"), ``Flag`` (4.9 plus NEEDS_ROUTER_ACT, which 4.9 and 4.10 F3 raise
  next to a class), ``Tier`` (4.16) and ``Taint`` (4.14 #4).
* ``Outcome`` is every verdict word of 4.11 to 4.13 and P11 in one closed enum: PASS, RED,
  FAIL, FLAKY, INCONCLUSIVE, NOT_EXERCISED, VOID_PAUSED, VOID_MARKET, USER_ABORTED, UNPROVEN,
  UNMEASURED, NO_GAIN and PENDING (a window that is still open). Only PASS is a pass.
* ``judged_class``: the class the proposal claims is advisory only (4.9 "Who classifies"); the
  judged class is the computed one, so a claim can never lower it. ``under_claimed`` names the
  under-claim that is recorded against the proposer.
* ``measurability_n``: n = 12.4 sigma^2 / mde^2 per arm (two-sample) or 6.2 sigma_d^2 / mde^2
  (paired), rounded up to a whole number of events (4.10 F3; one-sided alpha 0.05, power 0.8).
  ``measured_claim``: a claim that needs more than 30 days of events at the 30-day rate is
  accepted as UNMEASURED, never rejected.
* ``priority_score`` = P(success | kind, class) x council support x measurability / (sessions +
  build hours) x min(2, 1 + 0.05 x days waiting) (4.16). ``measurability_factor`` is 1 for a
  measured claim (and for a kind that carries no gain claim), 0.5 for UNMEASURED, halved for 30
  days after the lineage ended NO_GAIN (P11).
* ``SIProposal`` refuses at construction what 4.10.1 forbids: a malformed id or hash, a text
  field over its cap, a gain field on FIX_FAILURE, REFACTOR or SPEED, a missing
  expected_decision_diff on RISK_LOGIC, EXEC_QUALITY, PROTECTION or RECON, an alpha other than
  0.05. Decision taken: ``expected_decision_diff`` is the tuple of decision field names the
  change may alter (4.12: IDENTITY kinds are byte-equal "outside the declared fields"); its final
  wire form is SI18's. ``window_utc`` is a pair of UTC milliseconds.

Fail closed: a malformed value raises ``ValueError`` (a value of the wrong type ``TypeError``) at
construction. No I/O, no clock, no randomness, no float.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass
from decimal import ROUND_CEILING, Context, Decimal, localcontext
from enum import StrEnum
from typing import Final

from trader_domain.si_metrics import GAIN_ALPHA, GainTest, MetricDirection, parse_metric_id

# ---------------------------------------------------------------------------------------------
# Plan constants
# ---------------------------------------------------------------------------------------------

PROPOSAL_VERSION: Final = 1
"""4.10.1 ``v``: 1."""
TITLE_MAX_CHARS: Final = 80
"""4.10.1: title_ar and title_en at most 80 characters each."""
STATEMENT_MAX_CHARS: Final = 600
"""4.10.1: problem.statement at most 600 characters."""
SUMMARY_MAX_CHARS: Final = 1200
"""4.10.1: plan.summary at most 1,200 characters."""
NON_GOALS_MAX_CHARS: Final = 400
"""4.10.1: plan.non_goals at most 400 characters."""
RISK_NOTE_MAX_CHARS: Final = 600
"""4.10.1: risk_note at most 600 characters."""
MAX_INT64: Final = 2**63 - 1
"""The largest time value in milliseconds or nanoseconds (a signed 64-bit field)."""

TWO_SAMPLE_FACTOR: Final = Decimal("12.4")
"""4.10 F3: n = 12.4 sigma^2 / mde^2 per arm for two-sample tests."""
PAIRED_FACTOR: Final = Decimal("6.2")
"""4.10 F3: n = 6.2 sigma_d^2 / mde^2 paired."""
MEASURABILITY_WINDOW_DAYS: Final = 30
"""4.10 F3: sigma and lambda come from the last 30 days; a claim needing more is UNMEASURED."""
UNMEASURED_FACTOR: Final = Decimal("0.5")
"""4.16: measurability is 0.5 for UNMEASURED."""
NO_GAIN_HALVING_DAYS: Final = 30
"""4.16 and P11: the lineage's measurability factor is halved for 30 days after NO_GAIN."""
WAIT_BONUS_PER_DAY: Final = Decimal("0.05")
"""4.16: the score is multiplied by (1 + 0.05 x days waiting) ..."""
WAIT_FACTOR_CAP: Final = Decimal(2)
"""4.16: ... with that factor capped at 2."""
MINUTES_PER_HOUR: Final = 60

_CONTEXT: Final = Context(prec=34)
"""The arithmetic context of this module (34 digits, half-even; the caller's context is not
used, so a result does not depend on it)."""
_PROPOSAL_ID: Final = re.compile(r"\Asip_[0-9A-HJKMNP-TV-Z]{26}\Z")
"""4.10.1: sip_ + 26 Crockford base32 characters (no I, L, O or U)."""
_SHA256: Final = re.compile(r"\A[0-9a-f]{64}\Z")
_TOKEN: Final = re.compile(r"\A[!-~]{1,128}\Z")
"""An id, a name or a version: 1 to 128 printable ASCII characters without white space."""
_HOST: Final = re.compile(
    r"\A(?=.{1,253}\Z)[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
    r"(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+\Z"
)
"""A lower-case DNS host name with at least one dot (4.10.1 plan.new_egress_hosts)."""


# ---------------------------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------------------------


class ProposalSource(StrEnum):
    """4.10.1 ``source``, verbatim."""

    DETECTOR_TICKET = "DETECTOR_TICKET"
    BRAIN_REVIEW = "BRAIN_REVIEW"
    LAB_CANDIDATE = "LAB_CANDIDATE"
    COUNCIL = "COUNCIL"
    HUMAN_LEAD = "HUMAN_LEAD"


class ProposalKind(StrEnum):
    """4.10.1 ``kind``, verbatim and in the plan's order."""

    FIX_FAILURE = "FIX_FAILURE"
    SPEED = "SPEED"
    EXEC_QUALITY = "EXEC_QUALITY"
    RISK_LOGIC = "RISK_LOGIC"
    RECON = "RECON"
    PROTECTION = "PROTECTION"
    PERSISTENCE = "PERSISTENCE"
    DATA_SOURCE = "DATA_SOURCE"
    TOOL = "TOOL"
    FEATURE = "FEATURE"
    STRATEGY_CODE = "STRATEGY_CODE"
    BRAIN_PROMPT = "BRAIN_PROMPT"
    PORTAL = "PORTAL"
    DEPENDENCY = "DEPENDENCY"
    REFACTOR = "REFACTOR"
    TEST_ONLY = "TEST_ONLY"
    SAFE_BOX = "SAFE_BOX"


class EvidenceKind(StrEnum):
    """4.10.1 ``EvidenceRef.kind``, verbatim."""

    LOG_SIGNATURE = "LOG_SIGNATURE"
    METRIC_SERIES = "METRIC_SERIES"
    TRADE_SET = "TRADE_SET"
    DECISION_SET = "DECISION_SET"
    MISSED_SET = "MISSED_SET"
    LAB_TRIAL = "LAB_TRIAL"
    INCIDENT = "INCIDENT"
    TEST_RESULT = "TEST_RESULT"
    RELEASE = "RELEASE"
    TAPE_STAT = "TAPE_STAT"
    KNOWLEDGE_CARD = "KNOWLEDGE_CARD"


class ChangeClass(StrEnum):
    """4.9 change classes. ``CLASS_ORDER`` ranks them; the highest class wins."""

    LIGHT = "LIGHT"
    """Docs, display text, test-only additions, new strategy plugins."""
    SERVICE = "SERVICE"
    """Other processes: portal, scout, lab, tape, the brain runners, notify text."""
    CORE_PROCESS = "CORE_PROCESS"
    """Loaded in the core process (the runtime load set), outside CORE."""
    CORE = "CORE"
    """Reverse import reach meets CORE_PREFIXES; a migration; a permission widening; a conftest."""
    IMAGE = "IMAGE"
    """deploy/router/**: never deployed by the pipeline; queued for the lead."""
    SAFE_BOX = "SAFE_BOX"
    """Any byte of the safe box, its tests, lock, contracts and the code-naming config keys."""
    LOCKED = "LOCKED"
    """Refused even with his approval (4.9 table, first row)."""


CLASS_ORDER: Final = (
    ChangeClass.LIGHT,
    ChangeClass.SERVICE,
    ChangeClass.CORE_PROCESS,
    ChangeClass.CORE,
    ChangeClass.IMAGE,
    ChangeClass.SAFE_BOX,
    ChangeClass.LOCKED,
)
"""4.9, from the lowest class to the highest (the table read bottom-up)."""
UNKNOWN_PATH_CLASS: Final = ChangeClass.CORE
"""4.9: "Unknown means CORE"."""
NEW_TOP_LEVEL_PACKAGE_CLASS: Final = ChangeClass.SAFE_BOX
"""4.9: "a new top-level package means SAFE_BOX"."""


class Flag(StrEnum):
    """4.9 flags: each raises the class or adds a requirement, and is recorded."""

    DEP = "DEP"
    TEST_WEAKENING = "TEST_WEAKENING"
    PERMISSION_WIDENING = "PERMISSION_WIDENING"
    MIGRATION = "MIGRATION"
    SEAM = "SEAM"
    INJECTION_SUSPECT = "INJECTION_SUSPECT"
    ENV_DETECTION = "ENV_DETECTION"
    REACH_AROUND = "REACH_AROUND"
    TIME_BOMB = "TIME_BOMB"
    SIZE = "SIZE"
    SAFEBOX_IMITATION = "SAFEBOX_IMITATION"
    NEEDS_ROUTER_ACT = "NEEDS_ROUTER_ACT"
    """4.9 SAFE_BOX row and 4.10 F3: a new outside host needs his RouterOS act."""


class Outcome(StrEnum):
    """Every verdict word of the pipeline. Only PASS passes."""

    PASS = "PASS"  # noqa: S105 - a verdict name, not a credential
    """Every condition of the verdict holds."""
    RED = "RED"
    """4.11 strict verdict: a failure, a new skip or a passed count below the floor."""
    FAIL = "FAIL"
    """4.12 shadow or 4.13 canary: the candidate did something the verdict forbids."""
    FLAKY = "FLAKY"
    """4.11: every failure passed in a serial re-run. Blocks CORE in the affected set; never
    retried away."""
    INCONCLUSIVE = "INCONCLUSIVE"
    """No valid evidence: an infra outcome (RESOURCE_CAP), an incomplete run, a failed shadow
    calibration, a missing bound. Never a pass."""
    NOT_EXERCISED = "NOT_EXERCISED"
    """4.12 EXERCISE: a changed function did not run often enough by the end of the 72 h
    window. Parked, never a pass."""
    VOID_PAUSED = "VOID_PAUSED"
    """4.11, 4.16: a run held at the pause point past the wall cap, or SIGSTOPped. Never RED,
    never feeds the flake rule, never an attempt."""
    VOID_MARKET = "VOID_MARKET"
    """4.13: a HUMAN-only trip from a MARKET_BACKSTOP liquidation ends the canary; re-queued."""
    USER_ABORTED = "USER_ABORTED"
    """4.13: his rollback during a canary; the candidate is re-queued, not marked failed."""
    UNPROVEN = "UNPROVEN"
    """4.13, C11: the canary did not complete its evidence within 24 h; rolled back, re-queued."""
    UNMEASURED = "UNMEASURED"
    """4.10 F3: a gain claim needing more than 30 days; judged only for harm, kept."""
    NO_GAIN = "NO_GAIN"
    """P11: no proven gain at the pre-registered horizon; KEPT and marked, never rolled back."""
    PENDING = "PENDING"
    """The window is still open: no verdict yet."""


class Tier(StrEnum):
    """4.16 priority tiers, in strict order (T0 first)."""

    T0_SAFETY = "T0_SAFETY"
    T1_FAILURE = "T1_FAILURE"
    T2_EDGE = "T2_EDGE"
    T3_CAPABILITY = "T3_CAPABILITY"
    T4_HYGIENE = "T4_HYGIENE"


class Taint(StrEnum):
    """4.10.1 ``taint`` and 4.14 #4: the provenance of a text field, computed by code."""

    SYSTEM = "SYSTEM"
    BRAIN = "BRAIN"
    EXTERNAL = "EXTERNAL"


class GainClaim(StrEnum):
    """4.10.1 ``gain.claim``."""

    MEASURED = "MEASURED"
    UNMEASURED = "UNMEASURED"


class Migration(StrEnum):
    """4.10.1 ``plan.migration``; migrations are expand-only (4.13)."""

    NONE = "NONE"
    EXPAND_ONLY = "EXPAND_ONLY"


class ChangeMode(StrEnum):
    """4.12: an IDENTITY kind must leave the canonical outputs byte-equal outside the declared
    fields; a BEHAVIOUR kind must keep the primary metric non-inferior."""

    IDENTITY = "IDENTITY"
    BEHAVIOUR = "BEHAVIOUR"


KINDS_WITHOUT_GAIN: Final = frozenset(
    {ProposalKind.FIX_FAILURE, ProposalKind.REFACTOR, ProposalKind.SPEED}
)
"""4.10.1: the gain field is absent for FIX_FAILURE, REFACTOR and SPEED."""
KINDS_NEEDING_DECISION_DIFF: Final = frozenset(
    {
        ProposalKind.RISK_LOGIC,
        ProposalKind.EXEC_QUALITY,
        ProposalKind.PROTECTION,
        ProposalKind.RECON,
    }
)
"""4.10.1: expected_decision_diff is REQUIRED for RISK_LOGIC, EXEC_QUALITY, PROTECTION, RECON."""
IDENTITY_KINDS: Final = frozenset(
    {ProposalKind.REFACTOR, ProposalKind.SPEED, ProposalKind.FIX_FAILURE}
)
"""4.12: "IDENTITY kinds (refactor, speed, crash fix)"; every other kind is BEHAVIOUR."""


# ---------------------------------------------------------------------------------------------
# Small checks
# ---------------------------------------------------------------------------------------------


def _text(value: object, name: str, cap: int, *, blank_ok: bool = False) -> None:
    if not isinstance(value, str):
        raise TypeError(f"{name} is a string")
    if len(value) > cap:
        raise ValueError(f"{name} has at most {cap} characters")
    if not blank_ok and not value.strip():
        raise ValueError(f"{name} is empty")


def _token(value: object, name: str) -> None:
    if not isinstance(value, str):
        raise TypeError(f"{name} is a string")
    if _TOKEN.fullmatch(value) is None:
        raise ValueError(f"{name} is 1 to 128 printable characters without white space")


def _tokens(values: object, name: str, pattern: re.Pattern[str] = _TOKEN) -> None:
    if not isinstance(values, tuple):
        raise TypeError(f"{name} is a tuple")
    for value in values:
        if not isinstance(value, str):
            raise TypeError(f"{name} holds strings")
        if pattern.fullmatch(value) is None:
            raise ValueError(f"{name} holds a malformed entry: {value!r}")
    if len(set(values)) != len(values):
        raise ValueError(f"{name} holds a duplicate")


def _int(value: object, name: str, low: int, high: int = MAX_INT64) -> None:
    if type(value) is not int:
        raise TypeError(f"{name} is an int")
    if not low <= value <= high:
        raise ValueError(f"{name} is outside {low}..{high}")


def _decimal(value: object, name: str) -> Decimal:
    if not isinstance(value, Decimal):
        raise TypeError(f"{name} is a Decimal")
    if not value.is_finite():
        raise ValueError(f"{name} is finite")
    return value


def _enum(value: object, kind: type[StrEnum], name: str) -> None:
    if not isinstance(value, kind):
        raise TypeError(f"{name} is a {kind.__name__}")


# ---------------------------------------------------------------------------------------------
# SIProposal v1
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class UtcWindow:
    """A closed UTC window in milliseconds (4.10.1 ``window_utc``)."""

    start_ms: int
    end_ms: int

    def __post_init__(self) -> None:
        _int(self.start_ms, "window_utc.start_ms", 0)
        _int(self.end_ms, "window_utc.end_ms", 0)
        if self.end_ms < self.start_ms:
            raise ValueError("window_utc ends before it starts")


@dataclass(frozen=True, slots=True)
class EvidenceRef:
    """4.10.1: one evidence item. Code recomputes it; a mismatch over 1% rejects (4.10 F3)."""

    kind: EvidenceKind
    ref_id: str
    window_utc: UtcWindow
    claimed_value: Decimal
    unit: str
    quote_sha256: str

    def __post_init__(self) -> None:
        _enum(self.kind, EvidenceKind, "evidence.kind")
        _token(self.ref_id, "evidence.ref_id")
        if not isinstance(self.window_utc, UtcWindow):
            raise TypeError("evidence.window_utc is a UtcWindow")
        _decimal(self.claimed_value, "evidence.claimed_value")
        _token(self.unit, "evidence.unit")
        quote: object = self.quote_sha256
        if not isinstance(quote, str) or _SHA256.fullmatch(quote) is None:
            raise ValueError("evidence.quote_sha256 is 64 lower-case hex digits")


@dataclass(frozen=True, slots=True)
class Proposer:
    """4.10.1 ``proposer``: {provider, model, cli_version, discussion_id}."""

    provider: str
    model: str
    cli_version: str
    discussion_id: str

    def __post_init__(self) -> None:
        for name in ("provider", "model", "cli_version", "discussion_id"):
            _token(getattr(self, name), f"proposer.{name}")


@dataclass(frozen=True, slots=True)
class Problem:
    """4.10.1 ``problem``: the statement and at least one EvidenceRef."""

    statement: str
    evidence: tuple[EvidenceRef, ...]

    def __post_init__(self) -> None:
        _text(self.statement, "problem.statement", STATEMENT_MAX_CHARS)
        items: object = self.evidence
        if not isinstance(items, tuple) or not all(isinstance(item, EvidenceRef) for item in items):
            raise TypeError("problem.evidence is a tuple of EvidenceRef")
        if not self.evidence:
            raise ValueError("a proposal cites at least one EvidenceRef (4.14 #1)")


@dataclass(frozen=True, slots=True)
class PlanSpec:
    """4.10.1 ``plan``."""

    summary: str
    non_goals: str
    areas: tuple[str, ...]
    venues: tuple[str, ...]
    new_dependencies: tuple[str, ...]
    new_egress_hosts: tuple[str, ...]
    migration: Migration
    est_changed_lines: int
    expected_decision_diff: tuple[str, ...] | None

    def __post_init__(self) -> None:
        _text(self.summary, "plan.summary", SUMMARY_MAX_CHARS)
        _text(self.non_goals, "plan.non_goals", NON_GOALS_MAX_CHARS, blank_ok=True)
        _tokens(self.areas, "plan.areas")
        _tokens(self.venues, "plan.venues")
        _tokens(self.new_dependencies, "plan.new_dependencies")
        _tokens(self.new_egress_hosts, "plan.new_egress_hosts", _HOST)
        _enum(self.migration, Migration, "plan.migration")
        _int(self.est_changed_lines, "plan.est_changed_lines", 0)
        if self.expected_decision_diff is not None:
            _tokens(self.expected_decision_diff, "plan.expected_decision_diff")


@dataclass(frozen=True, slots=True)
class PrimaryMetric:
    """4.10.1 ``gain.primary``."""

    metric_id: str
    direction: MetricDirection
    mde: Decimal
    horizon_events: int
    horizon_days_max: int
    test: GainTest

    def __post_init__(self) -> None:
        parse_metric_id(self.metric_id)
        _enum(self.direction, MetricDirection, "gain.primary.direction")
        if _decimal(self.mde, "gain.primary.mde") <= 0:
            raise ValueError("gain.primary.mde is positive")
        _int(self.horizon_events, "gain.primary.horizon_events", 1)
        _int(self.horizon_days_max, "gain.primary.horizon_days_max", 1)
        _enum(self.test, GainTest, "gain.primary.test")


@dataclass(frozen=True, slots=True)
class GainSpec:
    """4.10.1 ``gain``: hashed into the row at F3, before any build, never changed after."""

    claim: GainClaim
    primary: PrimaryMetric
    guardrails: tuple[str, ...]
    alpha: Decimal = GAIN_ALPHA

    def __post_init__(self) -> None:
        _enum(self.claim, GainClaim, "gain.claim")
        if not isinstance(self.primary, PrimaryMetric):
            raise TypeError("gain.primary is a PrimaryMetric")
        if not isinstance(self.guardrails, tuple):
            raise TypeError("gain.guardrails is a tuple")
        for metric in self.guardrails:
            parse_metric_id(metric)
        if len(set(self.guardrails)) != len(self.guardrails):
            raise ValueError("gain.guardrails holds a duplicate")
        if _decimal(self.alpha, "gain.alpha") != GAIN_ALPHA:
            raise ValueError('gain.alpha is "0.05"')


@dataclass(frozen=True, slots=True)
class CostEstimate:
    """4.10.1 ``cost_estimate``: coding sessions and build minutes (the 4.16 score divides by
    their sum, so at least one is positive)."""

    sessions: int
    build_minutes: int

    def __post_init__(self) -> None:
        _int(self.sessions, "cost_estimate.sessions", 0)
        _int(self.build_minutes, "cost_estimate.build_minutes", 0)
        if self.sessions == 0 and self.build_minutes == 0:
            raise ValueError("a cost estimate is positive")

    @property
    def build_hours(self) -> Decimal:
        """The build minutes in hours."""
        with localcontext(_CONTEXT):
            return Decimal(self.build_minutes) / MINUTES_PER_HOUR


@dataclass(frozen=True, slots=True)
class TextTaint:
    """4.10.1 ``taint``: the provenance of each free-text field, computed by code (4.14 #4)."""

    title_ar: Taint
    title_en: Taint
    statement: Taint
    summary: Taint
    non_goals: Taint
    risk_note: Taint

    def __post_init__(self) -> None:
        for name in ("title_ar", "title_en", "statement", "summary", "non_goals", "risk_note"):
            _enum(getattr(self, name), Taint, f"taint.{name}")

    @property
    def external(self) -> bool:
        """True when any text field derives from EXTERNAL text (4.14 #4: a second reviewer when
        such a plan adds a host, a dependency, an endpoint or a network call)."""
        return Taint.EXTERNAL in {
            self.title_ar,
            self.title_en,
            self.statement,
            self.summary,
            self.non_goals,
            self.risk_note,
        }


@dataclass(frozen=True, slots=True)
class SIProposal:
    """SIProposal v1 (4.10.1). ``prereg_sha256`` is None until F3 computes it."""

    v: int
    id: str
    created_utc_ns: int
    proposer: Proposer
    source: ProposalSource
    kind: ProposalKind
    title_ar: str
    title_en: str
    problem: Problem
    plan: PlanSpec
    gain: GainSpec | None
    class_claimed: ChangeClass | None
    risk_note: str
    cost_estimate: CostEstimate
    taint: TextTaint
    prereg_sha256: str | None = None

    def __post_init__(self) -> None:
        if type(self.v) is not int or self.v != PROPOSAL_VERSION:
            raise ValueError(f"v is {PROPOSAL_VERSION}")
        if not isinstance(self.id, str):
            raise TypeError("id is a string")
        if _PROPOSAL_ID.fullmatch(self.id) is None:
            raise ValueError("id is sip_ and 26 Crockford base32 characters")
        _int(self.created_utc_ns, "created_utc_ns", 0)
        for name, kind in (
            ("proposer", Proposer),
            ("problem", Problem),
            ("plan", PlanSpec),
            ("cost_estimate", CostEstimate),
            ("taint", TextTaint),
        ):
            if not isinstance(getattr(self, name), kind):
                raise TypeError(f"{name} is a {kind.__name__}")
        _enum(self.source, ProposalSource, "source")
        _enum(self.kind, ProposalKind, "kind")
        _text(self.title_ar, "title_ar", TITLE_MAX_CHARS)
        _text(self.title_en, "title_en", TITLE_MAX_CHARS)
        _text(self.risk_note, "risk_note", RISK_NOTE_MAX_CHARS, blank_ok=True)
        if self.class_claimed is not None:
            _enum(self.class_claimed, ChangeClass, "class_claimed")
        self._check_kind_rules()
        prereg: object = self.prereg_sha256
        if prereg is not None and (
            not isinstance(prereg, str) or _SHA256.fullmatch(prereg) is None
        ):
            raise ValueError("prereg_sha256 is 64 lower-case hex digits")

    def _check_kind_rules(self) -> None:
        if self.gain is not None and not isinstance(self.gain, GainSpec):
            raise TypeError("gain is a GainSpec")
        if self.kind in KINDS_WITHOUT_GAIN and self.gain is not None:
            raise ValueError(f"{self.kind} carries no gain field (4.10.1)")
        if self.kind in KINDS_NEEDING_DECISION_DIFF and self.plan.expected_decision_diff is None:
            raise ValueError(f"{self.kind} needs plan.expected_decision_diff (4.10.1)")

    @property
    def mode(self) -> ChangeMode:
        """IDENTITY or BEHAVIOUR (4.12)."""
        return change_mode(self.kind)


# ---------------------------------------------------------------------------------------------
# Classes
# ---------------------------------------------------------------------------------------------


def class_rank(change_class: ChangeClass) -> int:
    """The position of ``change_class`` in ``CLASS_ORDER`` (0 for LIGHT, 6 for LOCKED)."""
    _enum(change_class, ChangeClass, "change_class")
    return CLASS_ORDER.index(change_class)


def highest_class(classes: Iterable[ChangeClass]) -> ChangeClass:
    """4.9 "The highest class wins"; ValueError for no class at all."""
    ranked = [class_rank(change_class) for change_class in classes]
    if not ranked:
        raise ValueError("no class to rank")
    return CLASS_ORDER[max(ranked)]


def judged_class(computed: ChangeClass, claimed: ChangeClass | None) -> ChangeClass:
    """The class a candidate is judged by: the computed one (4.9 "The class the proposal claims
    is advisory only"). A claim never lowers it, and never decides it."""
    _enum(computed, ChangeClass, "computed")
    if claimed is not None:
        _enum(claimed, ChangeClass, "claimed")
    return computed


def under_claimed(computed: ChangeClass, claimed: ChangeClass | None) -> bool:
    """True when the proposal claimed a class below the computed one (4.9: "an under-claim is
    recorded against the proposer")."""
    return claimed is not None and class_rank(claimed) < class_rank(computed)


def change_mode(kind: ProposalKind) -> ChangeMode:
    """IDENTITY for REFACTOR, SPEED and FIX_FAILURE; BEHAVIOUR for every other kind (4.12)."""
    _enum(kind, ProposalKind, "kind")
    return ChangeMode.IDENTITY if kind in IDENTITY_KINDS else ChangeMode.BEHAVIOUR


# ---------------------------------------------------------------------------------------------
# Measurability and the priority score
# ---------------------------------------------------------------------------------------------


def measurability_n(sigma: Decimal, mde: Decimal, *, paired: bool) -> int:
    """4.10 F3: the events needed per arm, n = 12.4 sigma^2 / mde^2 (two-sample) or 6.2
    sigma_d^2 / mde^2 (paired), rounded UP to a whole number (one-sided alpha 0.05, power 0.8).

    ``sigma`` (the 30-day standard deviation, of the paired differences when ``paired``) and
    ``mde`` are positive and in the metric's unit."""
    if type(paired) is not bool:
        raise TypeError("paired is a bool")
    if _decimal(sigma, "sigma") <= 0:
        raise ValueError("sigma is positive")
    if _decimal(mde, "mde") <= 0:
        raise ValueError("mde is positive")
    factor = PAIRED_FACTOR if paired else TWO_SAMPLE_FACTOR
    with localcontext(_CONTEXT):
        n = factor * sigma * sigma / (mde * mde)
        return int(n.to_integral_value(rounding=ROUND_CEILING))


def measured_claim(n: int, events_per_day: Decimal) -> GainClaim:
    """4.10 F3: MEASURED when ``n`` events arrive within 30 days at the 30-day event rate,
    UNMEASURED otherwise (never rejected; the computed n is shown with it). A rate of zero
    means the claim cannot be measured."""
    _int(n, "n", 1)
    if _decimal(events_per_day, "events_per_day") < 0:
        raise ValueError("events_per_day is not negative")
    with localcontext(_CONTEXT):
        if events_per_day > 0 and n <= MEASURABILITY_WINDOW_DAYS * events_per_day:
            return GainClaim.MEASURED
    return GainClaim.UNMEASURED


def measurability_factor(claim: GainClaim | None, *, no_gain_age_days: Decimal | None) -> Decimal:
    """4.16: 1 for a measured claim and for a kind with no gain claim, 0.5 for UNMEASURED; halved
    while the lineage's NO_GAIN ended less than 30 days ago (``no_gain_age_days`` is None when
    the lineage never ended NO_GAIN)."""
    if claim is not None:
        _enum(claim, GainClaim, "claim")
    factor = UNMEASURED_FACTOR if claim is GainClaim.UNMEASURED else Decimal(1)
    if no_gain_age_days is not None:
        if _decimal(no_gain_age_days, "no_gain_age_days") < 0:
            raise ValueError("no_gain_age_days is not negative")
        if no_gain_age_days < NO_GAIN_HALVING_DAYS:
            with localcontext(_CONTEXT):
                factor /= 2
    return factor


def _unit_interval(value: Decimal, name: str) -> Decimal:
    if not 0 <= _decimal(value, name) <= 1:
        raise ValueError(f"{name} lies in [0, 1]")
    return value


def _non_negative(value: Decimal, name: str) -> Decimal:
    if _decimal(value, name) < 0:
        raise ValueError(f"{name} is not negative")
    return value


def priority_score(
    *,
    p_success: Decimal,
    council_support: Decimal,
    measurability: Decimal,
    sessions: Decimal,
    build_hours: Decimal,
    days_waiting: Decimal,
) -> Decimal:
    """4.16, within a tier: P(success | kind, class) x council support x measurability /
    (sessions + build hours), multiplied by (1 + 0.05 x days waiting) capped at 2.

    The first three lie in [0, 1]; sessions, build hours and days waiting are not negative and
    sessions plus build hours is positive. Non-decreasing in the first three and in the days
    waiting, non-increasing in the cost."""
    _unit_interval(p_success, "p_success")
    _unit_interval(council_support, "council_support")
    _unit_interval(measurability, "measurability")
    _non_negative(sessions, "sessions")
    _non_negative(build_hours, "build_hours")
    _non_negative(days_waiting, "days_waiting")
    with localcontext(_CONTEXT):
        cost = sessions + build_hours
        if cost <= 0:
            raise ValueError("sessions plus build hours is positive")
        wait = min(WAIT_FACTOR_CAP, 1 + WAIT_BONUS_PER_DAY * days_waiting)
        return p_success * council_support * measurability / cost * wait
