"""The judge's verdicts on a candidate: the strict verdict of the full suite (J3) and the shadow
verdict (same data, no orders) (L0).

Owner document: the self-improvement and safe-box plan (.cache/si-design/PLAN.md), task SI11
    ("from si_verdict and si_promotion: strict_verdict; shadow_verdict; ..."; properties: "any
    evidence shortfall gives NOT_EXERCISED or INCONCLUSIVE, never PASS"; mutations: "skips
    ignored by the verdict", "INCONCLUSIVE counted as PASS", "VOID_PAUSED counted as RED"),
    section 4.11 J3 (the strict verdict; FLAKY; VOID_PAUSED), 4.16 (RESOURCE_CAP is an INFRA
    outcome) and 4.12 (shadow PASS).
Filled in: the self-improvement pipeline, task SI11 (after SI0; worktree-eligible). The bench
    (SI14) and the shadow harness (SI21) produce the evidence; the safe box keeps its own copy
    of the verdict it signs (SI12, SI14).

What is fixed here:

* ``strict_verdict`` (4.11): PASS needs 0 failed and 0 errors, skips at or below the base per
  reason, and passed at or above the base minus the declared retirements. A failure that passed
  in the serial re-run is FLAKY (never retried away: FLAKY is not PASS). The run's end decides
  first: a paused run (held past the wall cap, or SIGSTOPped) is VOID_PAUSED whatever it holds,
  never RED; a run killed by a job cap (or EFBIG) is INCONCLUSIVE with reason RESOURCE_CAP, never
  RED, FLAKY or a candidate FAIL; a run without every shard's report is INCONCLUSIVE.
* ``shadow_verdict`` (4.12): a failed CALIBRATION (the control twin diverges from the live record
  at more than 1% of decision points) is INCONCLUSIVE before anything else (the harness is wrong).
  Then FAIL on any SAFETY diff, any new exception signature, unexpected diffs above 1% of the
  decision points, and the mode's limits (IDENTITY: byte-equal canonical outputs outside the
  declared fields and CPU and RSS at most 1.10x; BEHAVIOUR: CPU and RSS at most 1.25x and the
  primary metric non-inferior: the lower bound of the paired difference, oriented so that larger
  is better, at least minus the margin). Then the evidence: every changed function ran at least
  20 times (CORE) or once (other classes), at least one decision point, and the primary bound
  when one is pre-registered. A shortfall extends the window (PENDING) until 72 h, then ends
  NOT_EXERCISED (exercise) or INCONCLUSIVE (the rest): parked, never a pass.
* Decisions taken: an empty list of changed functions is a shortfall (a shadow is run for code
  changes; SI21 decides whether a constant-only change needs one); a change with no
  pre-registered primary metric has no non-inferiority condition (F3 decides which have one).
* ``passes``: only PASS passes. ``counts_as_attempt`` and ``feeds_flake_rule``: a VOID_PAUSED run
  is never an attempt and never feeds the flake rule; an INCONCLUSIVE one neither (an infra or
  harness outcome is never charged to the candidate).

Fail closed: a malformed value raises ``ValueError`` (a value of the wrong type ``TypeError``).
No I/O, no clock, no randomness, no float.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Context, Decimal, localcontext
from enum import StrEnum
from types import MappingProxyType
from typing import Final

from trader_domain.si_model import ChangeClass, ChangeMode, Outcome

UNEXPECTED_DIFF_MAX: Final = Decimal("0.01")
"""4.12: unexpected diffs at most 1% of decision points."""
CALIBRATION_MAX: Final = Decimal("0.01")
"""4.12: the control twin may diverge from the live record at no more than 1% of points."""
IDENTITY_RESOURCE_MAX: Final = Decimal("1.10")
"""4.12: IDENTITY kinds keep CPU and RSS at most 1.10x."""
BEHAVIOUR_RESOURCE_MAX: Final = Decimal("1.25")
"""4.12: BEHAVIOUR kinds keep CPU and RSS at most 1.25x."""
CORE_EXERCISE_MIN: Final = 20
"""4.12 EXERCISE: every changed function ran at least 20 times (CORE) ..."""
OTHER_EXERCISE_MIN: Final = 1
"""... or at least once (other classes)."""
SHADOW_WINDOW_MAX_H: Final = Decimal(72)
"""4.12 EXERCISE: the window extends to 72 h and then ends as NOT_EXERCISED."""
_CONTEXT: Final = Context(prec=34)


class RunEnd(StrEnum):
    """How a J3 run (all its shards) ended."""

    COMPLETE = "COMPLETE"
    """Every shard ran to its end and reported."""
    PAUSED = "PAUSED"
    """A shard was held past the wall cap or SIGSTOPped (4.11, 4.16): VOID_PAUSED."""
    RESOURCE_CAP = "RESOURCE_CAP"
    """A job was killed by its caps or failed with EFBIG (4.16): INCONCLUSIVE."""
    INCOMPLETE = "INCOMPLETE"
    """A shard's report is missing: INCONCLUSIVE."""


class VerdictReason(StrEnum):
    """Why a verdict is not PASS (every reason found is listed, in this order)."""

    PAUSED = "PAUSED"
    RESOURCE_CAP = "RESOURCE_CAP"
    INCOMPLETE = "INCOMPLETE"
    FAILED = "FAILED"
    FLAKY = "FLAKY"
    SKIPS_ABOVE_BASE = "SKIPS_ABOVE_BASE"
    PASSED_BELOW_FLOOR = "PASSED_BELOW_FLOOR"
    CALIBRATION = "CALIBRATION"
    SAFETY_DIFF = "SAFETY_DIFF"
    NEW_EXCEPTION = "NEW_EXCEPTION"
    UNEXPECTED_DIFFS = "UNEXPECTED_DIFFS"
    NOT_BYTE_EQUAL = "NOT_BYTE_EQUAL"
    CPU = "CPU"
    RSS = "RSS"
    PRIMARY_INFERIOR = "PRIMARY_INFERIOR"
    NO_DECISIONS = "NO_DECISIONS"
    NO_CHANGED_FUNCTIONS = "NO_CHANGED_FUNCTIONS"
    EXERCISE = "EXERCISE"
    NO_PRIMARY_BOUND = "NO_PRIMARY_BOUND"


@dataclass(frozen=True, slots=True)
class Verdict:
    """An outcome, the reasons found (in ``VerdictReason`` order) and the test ids it names (the
    failing ids of a RED, the flaky ids of a FLAKY; empty otherwise)."""

    outcome: Outcome
    reasons: tuple[VerdictReason, ...]
    test_ids: frozenset[str] = frozenset()


def _ordered(found: set[VerdictReason]) -> tuple[VerdictReason, ...]:
    return tuple(reason for reason in VerdictReason if reason in found)


def _count(value: object, name: str) -> int:
    if type(value) is not int:
        raise TypeError(f"{name} is an int")
    if value < 0:
        raise ValueError(f"{name} is not negative")
    return value


def _ids(value: object, name: str) -> frozenset[str]:
    if not isinstance(value, frozenset) or not all(isinstance(item, str) for item in value):
        raise TypeError(f"{name} is a frozenset of test ids")
    return value


def _counts(value: object, name: str) -> Mapping[str, int]:
    if not isinstance(value, Mapping):
        raise TypeError(f"{name} maps a reason to a count")
    for key, count in value.items():
        if not isinstance(key, str):
            raise TypeError(f"{name} is keyed by strings")
        _count(count, f"{name}[{key!r}]")
    return MappingProxyType(dict(value))


def _ratio(value: object, name: str) -> Decimal:
    if not isinstance(value, Decimal):
        raise TypeError(f"{name} is a Decimal")
    if not value.is_finite() or value < 0:
        raise ValueError(f"{name} is finite and not negative")
    return value


@dataclass(frozen=True, slots=True)
class SuiteRun:
    """A J3 run of the candidate, all shards merged (the bench's report)."""

    end: RunEnd
    passed: int
    failed: frozenset[str]
    errors: frozenset[str]
    skipped: Mapping[str, int]
    serial_passed: frozenset[str] = frozenset()
    """The failing ids that passed when re-run serially (4.11: FLAKY)."""

    def __post_init__(self) -> None:
        if not isinstance(self.end, RunEnd):
            raise TypeError("end is a RunEnd")
        _count(self.passed, "passed")
        _ids(self.failed, "failed")
        _ids(self.errors, "errors")
        _ids(self.serial_passed, "serial_passed")
        if not self.serial_passed <= self.failed | self.errors:
            raise ValueError("serial_passed names only failing ids")
        object.__setattr__(self, "skipped", _counts(self.skipped, "skipped"))


@dataclass(frozen=True, slots=True)
class SuiteBase:
    """The base release's counts the strict verdict compares with."""

    passed: int
    skipped: Mapping[str, int]

    def __post_init__(self) -> None:
        _count(self.passed, "base passed")
        object.__setattr__(self, "skipped", _counts(self.skipped, "base skipped"))


def strict_verdict(run: SuiteRun, base: SuiteBase, *, retirements: int) -> Verdict:
    """4.11 J3, the strict verdict. ``retirements`` is the number of declared test retirements
    (the dynamic floor is the base's passed count minus them)."""
    if not isinstance(run, SuiteRun):
        raise TypeError("strict_verdict takes a SuiteRun")
    if not isinstance(base, SuiteBase):
        raise TypeError("strict_verdict takes a SuiteBase")
    _count(retirements, "retirements")
    if run.end is RunEnd.PAUSED:
        return Verdict(Outcome.VOID_PAUSED, (VerdictReason.PAUSED,))
    if run.end is RunEnd.RESOURCE_CAP:
        return Verdict(Outcome.INCONCLUSIVE, (VerdictReason.RESOURCE_CAP,))
    if run.end is RunEnd.INCOMPLETE:
        return Verdict(Outcome.INCONCLUSIVE, (VerdictReason.INCOMPLETE,))
    found: set[VerdictReason] = set()
    failing = run.failed | run.errors
    hard = failing - run.serial_passed
    if hard:
        found.add(VerdictReason.FAILED)
    elif failing:
        found.add(VerdictReason.FLAKY)
    if any(count > base.skipped.get(reason, 0) for reason, count in run.skipped.items()):
        found.add(VerdictReason.SKIPS_ABOVE_BASE)
    if run.passed < base.passed - retirements:
        found.add(VerdictReason.PASSED_BELOW_FLOOR)
    red = found - {VerdictReason.FLAKY}
    if red:
        return Verdict(Outcome.RED, _ordered(found), hard)
    if found:
        return Verdict(Outcome.FLAKY, _ordered(found), failing)
    return Verdict(Outcome.PASS, ())


@dataclass(frozen=True, slots=True)
class PrimaryBound:
    """The pre-registered primary metric in the shadow: the non-inferiority ``margin`` and the
    lower bound of the paired difference (candidate minus control, oriented so that larger is
    better), None while it cannot be computed."""

    margin: Decimal
    lcb: Decimal | None

    def __post_init__(self) -> None:
        _ratio(self.margin, "margin")
        lcb: object = self.lcb
        if lcb is not None and (not isinstance(lcb, Decimal) or not lcb.is_finite()):
            raise TypeError("lcb is a finite Decimal or None")


@dataclass(frozen=True, slots=True)
class ShadowEvidence:
    """What SHADOW-R and SHADOW-L observed for one candidate (4.12)."""

    mode: ChangeMode
    change_class: ChangeClass
    window_h: Decimal
    """Hours of shadow window covered so far (the window EXERCISE extends up to 72 h)."""
    decision_points: int
    calibration_divergent: int
    """Decision points where the CONTROL twin diverged from the live record."""
    safety_diffs: int
    unexpected_diffs: int
    new_exception_signatures: int
    canonical_equal: bool
    """IDENTITY: the canonical outputs are byte-equal outside the declared fields."""
    cpu_ratio: Decimal
    rss_ratio: Decimal
    primary: PrimaryBound | None
    exercise: Mapping[str, int]
    """Every changed function and how often it ran (sys.monitoring)."""

    def __post_init__(self) -> None:
        if not isinstance(self.mode, ChangeMode):
            raise TypeError("mode is a ChangeMode")
        if not isinstance(self.change_class, ChangeClass):
            raise TypeError("change_class is a ChangeClass")
        _ratio(self.window_h, "window_h")
        for name in (
            "decision_points",
            "calibration_divergent",
            "safety_diffs",
            "unexpected_diffs",
            "new_exception_signatures",
        ):
            _count(getattr(self, name), name)
        if self.calibration_divergent > self.decision_points:
            raise ValueError("calibration_divergent counts decision points")
        if type(self.canonical_equal) is not bool:
            raise TypeError("canonical_equal is a bool")
        _ratio(self.cpu_ratio, "cpu_ratio")
        _ratio(self.rss_ratio, "rss_ratio")
        if self.primary is not None and not isinstance(self.primary, PrimaryBound):
            raise TypeError("primary is a PrimaryBound or None")
        object.__setattr__(self, "exercise", _counts(self.exercise, "exercise"))


def _above_share(part: int, whole: int, limit: Decimal) -> bool:
    """``part / whole > limit``, exact (no division)."""
    return part > limit * whole


def _shadow_failures(evidence: ShadowEvidence) -> set[VerdictReason]:
    found: set[VerdictReason] = set()
    if evidence.safety_diffs:
        found.add(VerdictReason.SAFETY_DIFF)
    if evidence.new_exception_signatures:
        found.add(VerdictReason.NEW_EXCEPTION)
    if _above_share(evidence.unexpected_diffs, evidence.decision_points, UNEXPECTED_DIFF_MAX):
        found.add(VerdictReason.UNEXPECTED_DIFFS)
    identity = evidence.mode is ChangeMode.IDENTITY
    limit = IDENTITY_RESOURCE_MAX if identity else BEHAVIOUR_RESOURCE_MAX
    if identity and not evidence.canonical_equal:
        found.add(VerdictReason.NOT_BYTE_EQUAL)
    if evidence.cpu_ratio > limit:
        found.add(VerdictReason.CPU)
    if evidence.rss_ratio > limit:
        found.add(VerdictReason.RSS)
    primary = evidence.primary
    if not identity and primary is not None and primary.lcb is not None:
        with localcontext(_CONTEXT):
            if primary.lcb < -primary.margin:
                found.add(VerdictReason.PRIMARY_INFERIOR)
    return found


def _shadow_shortfalls(evidence: ShadowEvidence) -> set[VerdictReason]:
    found: set[VerdictReason] = set()
    if evidence.decision_points == 0:
        found.add(VerdictReason.NO_DECISIONS)
    if not evidence.exercise:
        found.add(VerdictReason.NO_CHANGED_FUNCTIONS)
    floor = CORE_EXERCISE_MIN if evidence.change_class is ChangeClass.CORE else OTHER_EXERCISE_MIN
    if any(count < floor for count in evidence.exercise.values()):
        found.add(VerdictReason.EXERCISE)
    primary = evidence.primary
    if evidence.mode is ChangeMode.BEHAVIOUR and primary is not None and primary.lcb is None:
        found.add(VerdictReason.NO_PRIMARY_BOUND)
    return found


def shadow_verdict(evidence: ShadowEvidence) -> Verdict:
    """4.12 shadow PASS, in this order: CALIBRATION, the failures, the evidence."""
    if not isinstance(evidence, ShadowEvidence):
        raise TypeError("shadow_verdict takes a ShadowEvidence")
    failures = _shadow_failures(evidence)
    shortfalls = _shadow_shortfalls(evidence)
    if _above_share(evidence.calibration_divergent, evidence.decision_points, CALIBRATION_MAX):
        found = {VerdictReason.CALIBRATION} | failures | shortfalls
        return Verdict(Outcome.INCONCLUSIVE, _ordered(found))
    if failures:
        return Verdict(Outcome.FAIL, _ordered(failures | shortfalls))
    if shortfalls:
        if evidence.window_h < SHADOW_WINDOW_MAX_H:
            return Verdict(Outcome.PENDING, _ordered(shortfalls))
        if VerdictReason.EXERCISE in shortfalls:
            return Verdict(Outcome.NOT_EXERCISED, _ordered(shortfalls))
        return Verdict(Outcome.INCONCLUSIVE, _ordered(shortfalls))
    return Verdict(Outcome.PASS, ())


def passes(outcome: Outcome) -> bool:
    """Only PASS passes: INCONCLUSIVE, NOT_EXERCISED, FLAKY, PENDING and the rest never do."""
    if not isinstance(outcome, Outcome):
        raise TypeError("outcome is an Outcome")
    return outcome is Outcome.PASS


def counts_as_attempt(outcome: Outcome) -> bool:
    """4.11 and 4.16: a VOID_PAUSED run never counts as one of the 3 attempts; an INCONCLUSIVE
    one (an infra or harness outcome) is never charged to the candidate either."""
    if not isinstance(outcome, Outcome):
        raise TypeError("outcome is an Outcome")
    return outcome not in {Outcome.VOID_PAUSED, Outcome.INCONCLUSIVE}


def feeds_flake_rule(outcome: Outcome) -> bool:
    """4.11: only a run that really ran to its end (PASS, RED or FLAKY) feeds the flake rule; a
    VOID_PAUSED run never does, nor an INCONCLUSIVE one."""
    if not isinstance(outcome, Outcome):
        raise TypeError("outcome is an Outcome")
    return outcome in {Outcome.PASS, Outcome.RED, Outcome.FLAKY}
