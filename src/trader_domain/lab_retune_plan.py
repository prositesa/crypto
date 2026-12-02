"""The pre-registered trial roster of one bounded Lab re-tune (L0).

Owner document: .cache/learning-design/PLAN.md, task LE12 "Lab bridge" (PLAN.md:1384-1399):
    "Schedule: a weekly bounded re-tune per lineage", "Candidates: +/-1 grid step on at most 4
    parameters, so at most 81 candidates", "window 365 days" and "Every evaluated candidate is a
    trial in the ledger, failures included"; its delivery note (PLAN.md:1788): "Every attempted
    trial counts in the existing ledger and multiple-testing budget; pin data/code/seed"; the
    config rows ``lab.retune.*`` (PLAN.md:746); .cache/ROADMAP.md:450 (LE-12).
Filled in: Phase 15 (LE12), the study plan slice.

"Is this lineage's re-tune due now, and if it is, which trials does its study hold?" The answer
is fixed BEFORE any candidate is evaluated, so the study's contribution to the multiple-testing
count is the plan's, never the number of evaluations that happened to finish.
``plan_retune_study`` works in a fixed order:

1. the lineage id is checked (``plan_vocab.is_lineage_id``);
2. the design is checked against the grid and schedule policies
   (``lab_retune_design.check_design_consistency``) before anything else, so an inconsistent
   design is refused even when nothing is due;
3. ``lab_retune_schedule.retune_due`` decides. Not due gives ``RetuneNotDue`` carrying the
   schedule's reason and slot verbatim; no grid is built and the axes are not even read;
4. when due, ``lab_retune_grid.retune_grid`` builds the candidates;
5. the frozen ``RetuneStudyPlan`` records the lineage, the due reason, the slot start, the window
   end, the design, the candidate ids in grid order and the status quo id. Its derived values are
   computed from those fields on every read, so they cannot disagree with them:
   ``window_start_ns`` (the window end minus ``design.window_ns``), ``trial_count`` (the number of
   candidates: every one is a trial, a failed evaluation included) and ``study_id``.

``study_id`` is ``content_id("rts_", payload)`` (GLOSSARY 2.13) over the canonical JSON object
with the keys ``candidate_ids``, ``design``, ``lineage_id``, ``reason``, ``slot_start_ns``,
``status_quo_id``, ``window_end_ns`` and ``window_start_ns``, where ``design`` holds every field
of the ``RetuneStudyDesign`` by name (read through ``dataclasses.fields``, so a field added there
enters the id too). An original ``source_event_ref`` is included when provided; ``None`` omits
that key and preserves the previous payload and study id. The reference distinguishes original
events at the same instant; it conveys no authority and changes no recorded time.

``require_full_roster`` is the L0 guard of "every evaluated candidate is a trial, failures
included": the ids an evaluation reports must be exactly the planned ids, each once. Otherwise
``RetuneRosterError`` names the missing ids (a dropped trial, for example one whose evaluation
failed), the foreign ids (trials the plan never registered) and the repeated ids.

The record checks itself on construction, so a plan built by hand obeys the same rules: a lineage
id; a due reason; for TRADES and QUIET_DAYS a slot start equal to the window end; for a THROTTLE a
slot start (or none) not after the window end; a window that starts at or after
1970-01-01T00:00:00Z; distinct candidate ids with the grid's ``rtc_`` prefix, at most
``design.max_candidates`` of them; and a status quo among them. The candidate cap of step 4 lives
there and only there: with a design that ``check_design_consistency`` accepted, ``retune_grid``
already refuses more candidates than the cap, and a second copy of the guard would make each
copy's mutant equivalent (AGENTS.md lesson 46). An empty roster is refused by the status quo rule.

Decisions the plan leaves open, taken here:

1. Where the study window ends. For TRADES and QUIET_DAYS the window ends at the slot start, and
   ``at_ns`` is neither in the plan nor in its id: the schedule judges those reasons with the
   facts at the slot start, so the study sees the data the decision saw, and planning again within
   the same slot (after a crash, or for a missed slot caught up on Monday) gives an equal plan with
   the same study id; the next slot gives another id. For THROTTLE the window ends at ``at_ns``,
   the instant of the THROTTLE, and ``at_ns`` is part of the id: a THROTTLE is due at once,
   whatever the slot, and two THROTTLE re-tunes at different instants are different studies.
2. A window that would start before 1970-01-01T00:00:00Z is refused, never shortened. So a
   THROTTLE before the first slot of the schedule grid is never planned (its window, at least
   ``interval_days`` >= 7 days long, cannot fit), although the record itself accepts a THROTTLE
   that has no slot.
3. The id covers the slot start and the status quo as well as the lineage, the reason, the
   window, the design and the candidate ids: two clipped grids can hold the same ids in the same
   order with a different status quo (one axis of step 1: current 9 with lower bound 9, or
   current 10 with upper bound 10, both give the values 9 and 10).
4. Whether a bar exactly on an end of the window belongs to the study is the Phase 12 split
   kernel's rule, applied to the two instants fixed here; this module only fixes them.

No I/O, no clock read, no float, no randomness.
"""

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, fields
from typing import Final

from trader_domain.canonical_json import content_id
from trader_domain.lab_retune_design import RetuneStudyDesign, check_design_consistency
from trader_domain.lab_retune_grid import (
    CANDIDATE_ID_PREFIX,
    RetuneAxis,
    RetuneGridPolicy,
    retune_grid,
)
from trader_domain.lab_retune_schedule import (
    DUE_REASONS,
    MAX_TS_UTC_NS,
    RetuneDue,
    RetuneReason,
    RetuneSchedulePolicy,
    retune_due,
)
from trader_domain.lab_vocab import MAX_REF_CHARS
from trader_domain.plan_vocab import is_lineage_id

STUDY_ID_PREFIX: Final = "rts_"
"""Engineering name, no document id: the prefix of a re-tune study id."""

NAMED_IDS_MAX: Final = 10
"""Engineering bound, no document id: the most ids of one kind a roster refusal names."""

ID_TEXT_MAX: Final = 40
"""Engineering bound, no document id: the characters of one id a refusal shows (an id of this
program has 30; a foreign text may have any length)."""

_SLOT_ANCHORED: Final = frozenset({RetuneReason.TRADES, RetuneReason.QUIET_DAYS})


class RetuneStudyPlanError(ValueError):
    """A study plan, or a value of one, that this module refuses."""


class RetuneRosterError(ValueError):
    """The evaluated roster is not the planned roster: ids missing, foreign or repeated.

    ``missing`` follows the plan order; ``foreign`` and ``duplicates`` follow the order in which
    each id first occurs in the evaluated roster. A foreign id given twice is in both.
    """

    def __init__(
        self,
        *,
        study_id: str,
        missing: tuple[str, ...],
        foreign: tuple[str, ...],
        duplicates: tuple[str, ...],
    ) -> None:
        self.study_id = study_id
        self.missing = missing
        self.foreign = foreign
        self.duplicates = duplicates
        super().__init__(
            f"the evaluated roster of {study_id} is not its planned roster: "
            f"missing {_named(missing)}; foreign {_named(foreign)}; repeated {_named(duplicates)}"
        )


def _named(ids: tuple[str, ...]) -> str:
    """The count of ``ids`` and the first ``NAMED_IDS_MAX`` of them, each cut to ``ID_TEXT_MAX``."""
    if not ids:
        return "0"
    shown = ", ".join(repr(text[:ID_TEXT_MAX]) for text in ids[:NAMED_IDS_MAX])
    rest = len(ids) - NAMED_IDS_MAX
    more = f" and {rest} more" if rest > 0 else ""
    return f"{len(ids)} ({shown}{more})"


def _require_lineage(lineage_id: object) -> str:
    if type(lineage_id) is not str:
        raise TypeError(f"lineage_id must be a str, not {type(lineage_id).__name__}")
    if not is_lineage_id(lineage_id):
        raise RetuneStudyPlanError(f"not a lineage id: {lineage_id[:ID_TEXT_MAX]!r}")
    return lineage_id


def _require_ns(name: str, value: object) -> int:
    """Return ``value`` when it is exactly an ``int`` (a ``bool`` is refused) of 0..year 9999."""
    if type(value) is not int:
        raise TypeError(f"{name} must be an int, not {type(value).__name__}")
    if not 0 <= value <= MAX_TS_UTC_NS:
        raise RetuneStudyPlanError(f"{name} must be in 0..{MAX_TS_UTC_NS}")
    return value


def _require_source_event_ref(value: object) -> None:
    if value is None:
        return
    if type(value) is not str:
        raise TypeError(f"source_event_ref must be a str or None, not {type(value).__name__}")
    if not 1 <= len(value) <= MAX_REF_CHARS:
        raise RetuneStudyPlanError(f"source_event_ref must contain 1..{MAX_REF_CHARS} characters")


def _check_window(window_end_ns: object, design: object) -> int:
    """The window end, when the design is exactly the class and the window starts at 0 or later."""
    if type(design) is not RetuneStudyDesign:
        raise TypeError("design must be a RetuneStudyDesign")
    end = _require_ns("window_end_ns", window_end_ns)
    if end < design.window_ns:
        raise RetuneStudyPlanError(
            f"a {design.window_days}-day window ending at {end} ns would start before "
            "1970-01-01T00:00:00Z"
        )
    return end


def _check_reason_and_slot(reason: object, slot_start_ns: object, window_end_ns: int) -> None:
    if type(reason) is not RetuneReason:
        raise TypeError("reason must be a RetuneReason")
    if reason not in DUE_REASONS:
        raise RetuneStudyPlanError(f"a study plan needs a due reason, not {reason.value}")
    if slot_start_ns is None:
        if reason is not RetuneReason.THROTTLE:
            raise RetuneStudyPlanError(f"a {reason.value} study needs its slot start")
        return
    slot = _require_ns("slot_start_ns", slot_start_ns)
    if reason in _SLOT_ANCHORED and slot != window_end_ns:
        raise RetuneStudyPlanError(f"a {reason.value} study window ends at its slot start")
    if slot > window_end_ns:
        raise RetuneStudyPlanError("the slot starts after the study window ends")


def _check_roster(candidate_ids: object, status_quo_id: object, max_candidates: int) -> None:
    if type(candidate_ids) is not tuple:
        raise TypeError(f"candidate_ids must be a tuple, not {type(candidate_ids).__name__}")
    for candidate_id in candidate_ids:
        if type(candidate_id) is not str:
            raise TypeError(f"a candidate id must be a str, not {type(candidate_id).__name__}")
        if not candidate_id.startswith(CANDIDATE_ID_PREFIX):
            raise RetuneStudyPlanError(f"not a candidate id: {candidate_id[:ID_TEXT_MAX]!r}")
    if len(set(candidate_ids)) != len(candidate_ids):
        raise RetuneStudyPlanError("a candidate id is planned twice")
    if len(candidate_ids) > max_candidates:
        raise RetuneStudyPlanError(
            f"{len(candidate_ids)} candidates exceed the design's max_candidates {max_candidates}"
        )
    if type(status_quo_id) is not str:
        raise TypeError(f"status_quo_id must be a str, not {type(status_quo_id).__name__}")
    if status_quo_id not in candidate_ids:
        raise RetuneStudyPlanError("the status quo is not a planned candidate")


@dataclass(frozen=True, slots=True, kw_only=True)
class RetuneNotDue:
    """The answer of ``plan_retune_study`` when nothing is due: the schedule's answer verbatim.

    ``slot_start_ns`` is ``None`` exactly for NOT_SLOT (before the first slot of the grid).
    """

    reason: RetuneReason
    slot_start_ns: int | None

    def __post_init__(self) -> None:
        if type(self.reason) is not RetuneReason:
            raise TypeError("reason must be a RetuneReason")
        if self.reason in DUE_REASONS:
            raise RetuneStudyPlanError(f"{self.reason.value} is a due reason")
        if (self.slot_start_ns is None) != (self.reason is RetuneReason.NOT_SLOT):
            raise RetuneStudyPlanError("NOT_SLOT, and only NOT_SLOT, has no slot")
        if self.slot_start_ns is not None:
            _require_ns("slot_start_ns", self.slot_start_ns)


@dataclass(frozen=True, slots=True, kw_only=True)
class RetuneStudyPlan:
    """The pre-registered roster of one due re-tune study. See the module docstring."""

    lineage_id: str
    reason: RetuneReason
    slot_start_ns: int | None
    window_end_ns: int
    design: RetuneStudyDesign
    candidate_ids: tuple[str, ...]
    status_quo_id: str
    source_event_ref: str | None = None

    def __post_init__(self) -> None:
        _require_lineage(self.lineage_id)
        end = _check_window(self.window_end_ns, self.design)
        _check_reason_and_slot(self.reason, self.slot_start_ns, end)
        _check_roster(self.candidate_ids, self.status_quo_id, self.design.max_candidates)
        _require_source_event_ref(self.source_event_ref)

    @property
    def window_start_ns(self) -> int:
        """The first instant of the study window: ``design.window_ns`` before its end."""
        return self.window_end_ns - self.design.window_ns

    @property
    def trial_count(self) -> int:
        """The trials of this study in the multiple-testing count: every planned candidate."""
        return len(self.candidate_ids)

    @property
    def study_id(self) -> str:
        """``content_id("rts_", ...)`` over every field of the plan (the module docstring)."""
        return content_id(STUDY_ID_PREFIX, self.to_payload())

    def to_payload(self) -> dict[str, object]:
        design = self.design
        payload: dict[str, object] = {
            "candidate_ids": list(self.candidate_ids),
            "design": {field.name: getattr(design, field.name) for field in fields(design)},
            "lineage_id": self.lineage_id,
            "reason": self.reason.value,
            "slot_start_ns": self.slot_start_ns,
            "status_quo_id": self.status_quo_id,
            "window_end_ns": self.window_end_ns,
            "window_start_ns": self.window_start_ns,
        }
        if self.source_event_ref is not None:
            payload["source_event_ref"] = self.source_event_ref
        return payload


def _window_end_ns(due: RetuneDue, at_ns: int) -> int:
    """Open decision 1: TRADES and QUIET_DAYS end at the slot start, a THROTTLE at ``at_ns``."""
    slot = due.slot_start_ns
    # A due answer other than THROTTLE always has a slot (``RetuneDue`` refuses one without);
    # the ``None`` test only narrows the type, and the record refuses such a study anyway.
    if due.reason is RetuneReason.THROTTLE or slot is None:
        return at_ns
    return slot


def plan_retune_study(  # noqa: PLR0913 - the schedule facts, the axes and the three policies
    *,
    lineage_id: str,
    at_ns: int,
    last_run_ns: int | None,
    new_trades: int,
    throttle: bool,
    axes: Iterable[RetuneAxis],
    design: RetuneStudyDesign,
    schedule_policy: RetuneSchedulePolicy,
    grid_policy: RetuneGridPolicy,
    source_event_ref: str | None = None,
) -> RetuneStudyPlan | RetuneNotDue:
    """The study a due re-tune of ``lineage_id`` holds, or the schedule's reason it is not due.

    ``at_ns``, ``last_run_ns``, ``new_trades`` and ``throttle`` are the facts of
    ``retune_due`` (the instant from the caller's own injected ``Clock``, never read here).

    Raises:
        TypeError: a value that is not exactly its type (a ``bool`` is never an ``int``), or a
            design or policy that is not exactly its class (a subclass included).
        RetuneStudyPlanError: a malformed lineage id, or a plan its record refuses (a window
            that would start before 1970-01-01T00:00:00Z, more candidates than the design's cap).
        RetuneDesignError: the design disagrees with the grid or schedule policy.
        RetuneGridError: the axes do not form a grid (only when the re-tune is due).
        ValueError: a schedule fact out of range (``retune_due``).
    """
    lineage = _require_lineage(lineage_id)
    check_design_consistency(design, grid_policy=grid_policy, schedule_policy=schedule_policy)
    due = retune_due(
        at_ns=at_ns,
        last_run_ns=last_run_ns,
        new_trades=new_trades,
        throttle=throttle,
        policy=schedule_policy,
    )
    if not due.due:
        return RetuneNotDue(reason=due.reason, slot_start_ns=due.slot_start_ns)
    grid = retune_grid(axes, grid_policy)
    return RetuneStudyPlan(
        lineage_id=lineage,
        reason=due.reason,
        slot_start_ns=due.slot_start_ns,
        window_end_ns=_window_end_ns(due, at_ns),
        design=design,
        candidate_ids=tuple(candidate.candidate_id for candidate in grid.candidates),
        status_quo_id=grid.status_quo.candidate_id,
        source_event_ref=source_event_ref,
    )


def require_full_roster(plan: RetuneStudyPlan, candidate_ids: Iterable[str]) -> tuple[str, ...]:
    """The planned ids in plan order, when ``candidate_ids`` holds exactly them, each once.

    Raises:
        TypeError: ``plan`` is not exactly a ``RetuneStudyPlan``, ``candidate_ids`` is one text
            rather than a collection of ids, or an id is not exactly a ``str``.
        RetuneRosterError: a planned id is missing, an id is foreign to the plan, or an id is
            given more than once.
    """
    if type(plan) is not RetuneStudyPlan:
        raise TypeError("plan must be a RetuneStudyPlan")
    if isinstance(candidate_ids, str):
        raise TypeError("candidate_ids must be a collection of ids, not one str")
    given = tuple(candidate_ids)
    for candidate_id in given:
        if type(candidate_id) is not str:
            raise TypeError(f"a candidate id must be a str, not {type(candidate_id).__name__}")
    planned = frozenset(plan.candidate_ids)
    counts = Counter(given)
    missing = tuple(name for name in plan.candidate_ids if name not in counts)
    foreign = tuple(name for name in counts if name not in planned)
    duplicates = tuple(name for name, seen in counts.items() if seen > 1)
    if missing or foreign or duplicates:
        raise RetuneRosterError(
            study_id=plan.study_id, missing=missing, foreign=foreign, duplicates=duplicates
        )
    return plan.candidate_ids
