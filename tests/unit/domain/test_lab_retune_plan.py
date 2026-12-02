"""LE12 study plan: the pre-registered trial roster of one re-tune (PLAN.md:1384-1399 and :1788).

Every instant is a fixed literal built from a known UTC date (the anchor of the schedule test,
2026-01-04T01:00:00Z = 1_767_488_400 s); no clock is read and nothing sleeps. Each rule's control
runs the real module on concrete input and shows the adjacent value that gives the other answer,
with the exact refusal (class and message) of the intended guard, so a refusal by a later
unrelated guard does not pass.

Each control has at least one mutant (lesson 81): an in-memory copy of the real module text with
one anchored replacement, executed into a throwaway module object (the file is never touched).
The control holds on the real module and on an unchanged copy, and fails with an AssertionError
on its mutant. A missing or repeated anchor is a ``MutantNotAppliedError``, never a kill.
"""

import ast
import sys
from collections.abc import Callable, Iterator
from dataclasses import FrozenInstanceError, fields, replace
from datetime import UTC, datetime
from decimal import Decimal
from functools import partial
from pathlib import Path
from types import ModuleType
from typing import Any, Final, NamedTuple

import pytest

from trader_domain import lab_retune_plan
from trader_domain.canonical_json import canonical_bytes, content_id
from trader_domain.clock import NS_PER_S, utc_datetime_from_ns
from trader_domain.lab_retune_design import (
    RETUNE_STUDY_DESIGN,
    RetuneDesignError,
    RetuneStudyDesign,
)
from trader_domain.lab_retune_grid import (
    RETUNE_GRID_POLICY,
    RetuneAxis,
    RetuneGrid,
    RetuneGridError,
    RetuneGridPolicy,
    retune_grid,
)
from trader_domain.lab_retune_schedule import (
    MAX_TS_UTC_NS,
    NS_PER_DAY,
    NS_PER_HOUR,
    SUNDAY,
    RetuneReason,
    RetuneSchedulePolicy,
    retune_due,
)

type ModuleControl = Callable[[ModuleType], None]
type TextControl = Callable[[str], None]

SOURCE: Final = Path(str(lab_retune_plan.__file__))
MUTANT_NAME: Final = "lab_retune_plan_mutant"
_REFUSALS: Final = (TypeError, ValueError, ArithmeticError, AttributeError)

THROTTLE: Final = RetuneReason.THROTTLE
TRADES: Final = RetuneReason.TRADES
QUIET_DAYS: Final = RetuneReason.QUIET_DAYS
NOT_SLOT: Final = RetuneReason.NOT_SLOT
SLOT_ALREADY_RUN: Final = RetuneReason.SLOT_ALREADY_RUN
NOT_ENOUGH: Final = RetuneReason.NOT_ENOUGH

POLICY: Final = RetuneSchedulePolicy()
DESIGN: Final = RETUNE_STUDY_DESIGN
# A 7-day study: the shortest window the plan schedule (interval 7 days) accepts.
SHORT_DESIGN: Final = RetuneStudyDesign(window_days=7)
WEEK_NS: Final = 7 * NS_PER_DAY
# 2026-01-04T01:00:00Z, the first Sunday 01:00 UTC of 2026 (the schedule test's anchor).
SLOT_NS: Final = 1_767_488_400 * NS_PER_S
NEXT_SLOT_NS: Final = SLOT_NS + WEEK_NS
# 2026-01-07T12:00:00Z, a Wednesday inside the week of SLOT_NS.
WEDNESDAY_NS: Final = SLOT_NS + 3 * NS_PER_DAY + 11 * NS_PER_HOUR
# 2025-12-30T09:00:00Z, a Tuesday before SLOT_NS (a run in the previous slot's week).
EARLIER_RUN_NS: Final = SLOT_NS - 4 * NS_PER_DAY - 16 * NS_PER_HOUR
# 2025-01-04T01:00:00Z, 365 days before SLOT_NS: the start of the plan window ending there.
WINDOW_START_NS: Final = 1_735_952_400 * NS_PER_S
# This week's slot already run: five ns after its start.
USED_RUN_NS: Final = SLOT_NS + 5
# 2026-02-01T01:00:00Z, four slots after SLOT_NS, and a run exactly 30 days before it.
QUIET_SLOT_NS: Final = SLOT_NS + 4 * WEEK_NS
QUIET_RUN_NS: Final = QUIET_SLOT_NS - 30 * NS_PER_DAY
LINEAGE: Final = "crp1_pump_follow"

# The plan values of the study design, by field name, as the study id must hold them.
PLAN_DESIGN_FIELDS: Final = {
    "cpcv_groups": 10,
    "cpcv_test_groups": 2,
    "cscv_blocks": 12,
    "max_candidates": 81,
    "stress_multiple": Decimal("2.0"),
    "window_days": 365,
}
# The slice rule: the plan module never reaches these (the gate, the P12 kernels, learning).
FORBIDDEN_IMPORT_WORDS: Final = ("lab_retune_gate", "lab_stats", "lab_splits", "lab_gate", "learn_")
ALLOWED_IMPORTS: Final = frozenset(
    {
        "collections",
        "collections.abc",
        "dataclasses",
        "typing",
        "trader_domain.canonical_json",
        "trader_domain.lab_retune_design",
        "trader_domain.lab_retune_grid",
        "trader_domain.lab_retune_schedule",
        "trader_domain.lab_vocab",
        "trader_domain.plan_vocab",
    }
)
IMPURE_MODULES: Final = frozenset(
    {"random", "secrets", "uuid", "time", "datetime", "os", "io", "pathlib", "trader_domain.clock"}
)


def _axis(name: str, current: str, step: str, lower: str, upper: str) -> RetuneAxis:
    return RetuneAxis(name, Decimal(current), Decimal(step), Decimal(lower), Decimal(upper))


# A whole 3 x 3 grid (no point leaves its bounds), then two more axes for a whole 3**4 grid.
AXES: Final = (_axis("a", "10", "1", "0", "100"), _axis("b", "50", "10", "0", "1000"))
FOUR_AXES: Final = (*AXES, _axis("c", "5", "1", "0", "10"), _axis("d", "3", "1", "0", "9"))
# Two clipped one-axis grids with the same values 9 and 10 and a different status quo.
LOW_AXES: Final = (_axis("a", "9", "1", "9", "10"),)
HIGH_AXES: Final = (_axis("a", "10", "1", "9", "10"),)
GRID: Final = retune_grid(AXES)
GRID_IDS: Final = tuple(candidate.candidate_id for candidate in GRID.candidates)
STATUS_QUO_ID: Final = GRID.status_quo.candidate_id

# The complete valid call: TRADES at the slot start, the last run in the previous slot's week.
BASE_CALL: Final[dict[str, object]] = {
    "lineage_id": LINEAGE,
    "at_ns": SLOT_NS,
    "last_run_ns": EARLIER_RUN_NS,
    "new_trades": 100,
    "throttle": False,
    "axes": AXES,
    "design": DESIGN,
    "schedule_policy": POLICY,
    "grid_policy": RETUNE_GRID_POLICY,
}
# The record that complete valid call builds.
RECORD: Final[dict[str, object]] = {
    "lineage_id": LINEAGE,
    "reason": TRADES,
    "slot_start_ns": SLOT_NS,
    "window_end_ns": SLOT_NS,
    "design": DESIGN,
    "candidate_ids": GRID_IDS,
    "status_quo_id": STATUS_QUO_ID,
}


class Refused(NamedTuple):
    """The refusal a call raised: its exact class and its message."""

    error: type[BaseException]
    message: str


class RosterRefusal(NamedTuple):
    """A ``RetuneRosterError``: the ids it names and its message."""

    missing: tuple[str, ...]
    foreign: tuple[str, ...]
    duplicates: tuple[str, ...]
    message: str


class MutantNotAppliedError(LookupError):
    """An anchor that is missing or repeated; never an AssertionError, so never a kill."""


class LooseDesign(RetuneStudyDesign):
    """A design subclass: not exactly the design class."""


class LooseGridPolicy(RetuneGridPolicy):
    """A grid policy subclass: not exactly the policy class."""


class LooseSchedulePolicy(RetuneSchedulePolicy):
    """A schedule policy subclass: not exactly the policy class."""


class _WatchedAxes:
    """An iterable of axes that counts how often it is read."""

    def __init__(self, axes: tuple[RetuneAxis, ...]) -> None:
        self._axes = axes
        self.reads = 0

    def __iter__(self) -> Iterator[RetuneAxis]:
        self.reads += 1
        return iter(self._axes)


def _outcome(call: Callable[[], object]) -> object:
    """The value of ``call()``, or the refusal it raised."""
    try:
        value = call()
    except _REFUSALS as error:
        return Refused(type(error), str(error))
    return value


def _plan(module: ModuleType, **changes: object) -> object:
    """``plan_retune_study`` of ``module`` on the base call with ``changes``, or its refusal."""
    return _outcome(partial(module.plan_retune_study, **{**BASE_CALL, **changes}))


def _built(module: ModuleType, **changes: object) -> Any:
    """The plan ``_plan`` builds; anything else is an AssertionError."""
    plan = _plan(module, **changes)
    assert type(plan) is module.RetuneStudyPlan, plan
    return plan


def _record(module: ModuleType, **changes: object) -> object:
    """A ``RetuneStudyPlan`` of ``module`` built by hand from the base record, or its refusal."""
    return _outcome(partial(module.RetuneStudyPlan, **{**RECORD, **changes}))


def _not_due(module: ModuleType, reason: object, slot_start_ns: object) -> object:
    """A ``RetuneNotDue`` of ``module``, or its refusal."""
    return _outcome(partial(module.RetuneNotDue, reason=reason, slot_start_ns=slot_start_ns))


def _roster(module: ModuleType, plan: object, ids: object) -> object:
    """``require_full_roster`` of ``module``: the accepted ids, or the refusal it raised."""
    try:
        accepted = module.require_full_roster(plan, ids)
    except module.RetuneRosterError as error:
        return RosterRefusal(error.missing, error.foreign, error.duplicates, str(error))
    except _REFUSALS as error:
        return Refused(type(error), str(error))
    return accepted


def _roster_message(
    plan: Any, *, missing: str = "0", foreign: str = "0", repeated: str = "0"
) -> str:
    return (
        f"the evaluated roster of {plan.study_id} is not its planned roster: "
        f"missing {missing}; foreign {foreign}; repeated {repeated}"
    )


def _listed(ids: tuple[str, ...]) -> str:
    """How a refusal names at most ten ids of at most 40 characters: the count, then each."""
    return f"{len(ids)} (" + ", ".join(repr(text) for text in ids) + ")"


def _plan_wide_grid(axes: tuple[RetuneAxis, ...], _policy: RetuneGridPolicy) -> RetuneGrid:
    """A substituted grid supplier that ignores the policy it is given (the plan's 3**4 cap)."""
    return retune_grid(axes, RETUNE_GRID_POLICY)


def _source() -> str:
    return SOURCE.read_text(encoding="utf-8")


def _replace_once(text: str, anchor: str, replacement: str) -> str:
    if text.count(anchor) != 1:
        raise MutantNotAppliedError(anchor)
    return text.replace(anchor, replacement)


def _execute(monkeypatch: pytest.MonkeyPatch, text: str) -> ModuleType:
    """``text`` executed into a throwaway module object under the real module's file name."""
    module = ModuleType(MUTANT_NAME)
    module.__file__ = str(SOURCE)
    monkeypatch.setitem(sys.modules, MUTANT_NAME, module)
    exec(compile(text, str(SOURCE), "exec"), module.__dict__)  # noqa: S102 - the in-memory mutant
    return module


def _mutant(monkeypatch: pytest.MonkeyPatch, anchor: str, replacement: str) -> ModuleType:
    """An executed in-memory copy of the real module text with one anchored replacement."""
    return _execute(monkeypatch, _replace_once(_source(), anchor, replacement))


# --- module controls: each runs the subject of ``module`` on concrete input ----------------------


def due_plan_records_the_study(module: ModuleType) -> None:
    """A due TRADES slot: the grid's ids in grid order, its status quo, 9 trials, 365 days."""
    plan = _built(module)
    assert plan == module.RetuneStudyPlan(**RECORD)
    assert plan.candidate_ids == GRID_IDS
    # The status quo is the centre (0, 0) of the 3 x 3 grid, the fifth candidate in grid order.
    assert plan.status_quo_id == GRID_IDS[4]
    assert plan.trial_count == 9
    assert (plan.window_start_ns, plan.window_end_ns) == (WINDOW_START_NS, SLOT_NS)
    assert plan.window_end_ns - plan.window_start_ns == DESIGN.window_ns == 365 * NS_PER_DAY
    # The adjacent value: 99 trades at the slot start are not enough.
    assert _plan(module, new_trades=99) == _not_due(module, NOT_ENOUGH, SLOT_NS)


def trial_count_counts_every_planned_candidate(module: ModuleType) -> None:
    """1 to 4 axes give 3, 9, 27 and 81 trials; a clipped one-axis grid gives 2."""
    for count, trials in ((1, 3), (2, 9), (3, 27), (4, 81)):
        plan = _built(module, axes=FOUR_AXES[:count])
        grid = retune_grid(FOUR_AXES[:count])
        assert plan.candidate_ids == tuple(candidate.candidate_id for candidate in grid.candidates)
        assert plan.trial_count == trials == len(set(plan.candidate_ids))
    assert _built(module, axes=LOW_AXES).trial_count == 2


def slot_studies_are_idempotent_within_a_slot(module: ModuleType) -> None:
    """Open decision 1: TRADES and QUIET_DAYS end at the slot start; at_ns is not in the id."""
    base = _built(module)
    for at_ns in (SLOT_NS + 1, WEDNESDAY_NS, NEXT_SLOT_NS - 1):
        again = _built(module, at_ns=at_ns)
        assert again.window_end_ns == SLOT_NS
        assert again == base
        assert again.study_id == base.study_id
    # The adjacent slot: the same facts at the next Sunday 01:00 are another study.
    later = _built(module, at_ns=NEXT_SLOT_NS)
    assert (later.slot_start_ns, later.window_end_ns) == (NEXT_SLOT_NS, NEXT_SLOT_NS)
    assert later.study_id != base.study_id
    # QUIET_DAYS: planned at the slot start, and again on Wednesday for the same missed slot.
    quiet = _built(module, at_ns=QUIET_SLOT_NS, last_run_ns=QUIET_RUN_NS, new_trades=0)
    assert (quiet.reason, quiet.window_end_ns) == (QUIET_DAYS, QUIET_SLOT_NS)
    caught_up = _built(
        module, at_ns=QUIET_SLOT_NS + 3 * NS_PER_DAY, last_run_ns=QUIET_RUN_NS, new_trades=0
    )
    assert caught_up == quiet
    assert caught_up.study_id == quiet.study_id


def a_throttle_study_ends_at_the_throttle(module: ModuleType) -> None:
    """Open decision 1: a THROTTLE window ends at at_ns, and at_ns is part of the study id."""
    used = {"last_run_ns": USED_RUN_NS, "new_trades": 0}
    assert _plan(module, at_ns=WEDNESDAY_NS, **used) == _not_due(module, SLOT_ALREADY_RUN, SLOT_NS)
    plan = _built(module, at_ns=WEDNESDAY_NS, throttle=True, **used)
    assert (plan.reason, plan.slot_start_ns) == (THROTTLE, SLOT_NS)
    assert (plan.window_start_ns, plan.window_end_ns) == (
        WEDNESDAY_NS - 365 * NS_PER_DAY,
        WEDNESDAY_NS,
    )
    # The adjacent instant: one ns later is another study.
    later = _built(module, at_ns=WEDNESDAY_NS + 1, throttle=True, **used)
    assert later.window_end_ns == WEDNESDAY_NS + 1
    assert later.study_id != plan.study_id
    # A THROTTLE at the slot start has the TRADES study's window; the reason tells them apart.
    trades = _built(module)
    throttled = _built(module, throttle=True)
    assert (throttled.reason, throttled.window_end_ns) == (THROTTLE, trades.window_end_ns)
    assert throttled.study_id != trades.study_id


def a_window_before_1970_is_refused(module: ModuleType) -> None:
    """Open decision 2: a window that would start before 1970 is refused, never shortened."""
    error = module.RetuneStudyPlanError
    first = POLICY.first_slot_ns
    short = {"last_run_ns": None, "design": SHORT_DESIGN}

    def refusal(end: int) -> Refused:
        return Refused(
            error, f"a 7-day window ending at {end} ns would start before 1970-01-01T00:00:00Z"
        )

    fits = _built(module, at_ns=WEEK_NS, new_trades=0, throttle=True, **short)
    assert (fits.window_start_ns, fits.window_end_ns, fits.slot_start_ns) == (0, WEEK_NS, first)
    assert _plan(module, at_ns=WEEK_NS - 1, new_trades=0, throttle=True, **short) == refusal(
        WEEK_NS - 1
    )
    # Before the first slot a THROTTLE has no slot, and its window cannot fit either.
    assert _plan(module, at_ns=first - 1, new_trades=0, throttle=True, **short) == refusal(
        first - 1
    )
    # A slot study: the first slot of the grid is too early, the next one fits exactly.
    assert _plan(module, at_ns=first, new_trades=100, **short) == refusal(first)
    second = _built(module, at_ns=first + WEEK_NS, new_trades=100, **short)
    assert (second.window_start_ns, second.window_end_ns) == (first, first + WEEK_NS)


def nothing_due_returns_the_schedule_answer_and_reads_no_axis(module: ModuleType) -> None:
    """Not due: the schedule's reason and slot verbatim, no grid built, no axis read."""
    cases: tuple[tuple[int, int | None, int], ...] = (
        (SLOT_NS, EARLIER_RUN_NS, 99),
        (WEDNESDAY_NS, USED_RUN_NS, 100),
        (POLICY.first_slot_ns - 1, None, 100),
    )
    reasons: set[RetuneReason] = set()
    for at_ns, last_run_ns, new_trades in cases:
        facts = {"at_ns": at_ns, "last_run_ns": last_run_ns, "new_trades": new_trades}
        schedule = retune_due(
            at_ns=at_ns,
            last_run_ns=last_run_ns,
            new_trades=new_trades,
            throttle=False,
            policy=POLICY,
        )
        watched = _WatchedAxes(AXES)
        answer = _plan(module, axes=watched, **facts)
        assert answer == _not_due(module, schedule.reason, schedule.slot_start_ns)
        assert watched.reads == 0
        # Axes that form no grid change nothing while nothing is due.
        assert _plan(module, axes=(), **facts) == answer
        reasons.add(schedule.reason)
    assert reasons == {NOT_ENOUGH, SLOT_ALREADY_RUN, NOT_SLOT}
    # The adjacent due call reads the axes once, and refuses axes that form no grid.
    watched = _WatchedAxes(AXES)
    assert type(_plan(module, axes=watched)) is module.RetuneStudyPlan
    assert watched.reads == 1
    assert _plan(module, axes=()) == Refused(RetuneGridError, "a grid has 1 to 4 axes, not 0")


def the_design_is_checked_before_the_schedule(module: ModuleType) -> None:
    """An inconsistent design is refused even when nothing is due."""
    not_due = _not_due(module, NOT_ENOUGH, SLOT_NS)
    assert _plan(module, new_trades=99) == not_due
    small = RetuneStudyDesign(max_candidates=27)
    assert _plan(module, new_trades=99, design=small) == Refused(
        RetuneDesignError, "max_candidates 27 differs from the grid policy's 81"
    )
    # The adjacent consistent pair answers the schedule.
    small_grid = RetuneGridPolicy(max_params=3, max_candidates=27)
    assert _plan(module, new_trades=99, design=small, grid_policy=small_grid) == not_due
    fortnight = RetuneSchedulePolicy(interval_days=14)
    assert _plan(
        module, new_trades=99, design=RetuneStudyDesign(window_days=13), schedule_policy=fortnight
    ) == Refused(
        RetuneDesignError, "the re-tune interval of 14 days is longer than the 13-day study window"
    )
    fits = _plan(
        module, new_trades=99, design=RetuneStudyDesign(window_days=14), schedule_policy=fortnight
    )
    assert type(fits) is module.RetuneNotDue


def the_lineage_is_checked_first(module: ModuleType) -> None:
    """A lineage id is refused before the design and the schedule, even when nothing is due."""
    error = module.RetuneStudyPlanError
    not_due = _not_due(module, NOT_ENOUGH, SLOT_NS)
    for good in ("abc", LINEAGE, "a" * 40):
        assert _plan(module, lineage_id=good, new_trades=99) == not_due
    for bad in ("ab", "a" * 41, "Crp1_pump", "1abc", "crp1-pump", ""):
        assert _plan(module, lineage_id=bad, new_trades=99) == Refused(
            error, f"not a lineage id: {bad[:40]!r}"
        )
    for value, name in ((None, "NoneType"), (b"crp1_pump", "bytes"), (7, "int")):
        assert _plan(module, lineage_id=value, new_trades=99) == Refused(
            TypeError, f"lineage_id must be a str, not {name}"
        )
    small = RetuneStudyDesign(max_candidates=27)
    assert _plan(module, lineage_id="ab", design=small, new_trades=99) == Refused(
        error, "not a lineage id: 'ab'"
    )


def the_record_refuses_a_malformed_lineage(module: ModuleType) -> None:
    """A plan built by hand has a lineage id too."""
    assert type(_record(module)) is module.RetuneStudyPlan
    assert _record(module, lineage_id="Crp1") == Refused(
        module.RetuneStudyPlanError, "not a lineage id: 'Crp1'"
    )
    assert _record(module, lineage_id=None) == Refused(
        TypeError, "lineage_id must be a str, not NoneType"
    )


def study_id_is_the_content_id_of_its_payload(module: ModuleType) -> None:
    """The documented payload: every field of the plan and every field of the design."""
    assert set(PLAN_DESIGN_FIELDS) == {field.name for field in fields(RetuneStudyDesign)}
    trades = _built(module)
    assert trades.study_id == content_id(
        "rts_",
        {
            "candidate_ids": list(GRID_IDS),
            "design": PLAN_DESIGN_FIELDS,
            "lineage_id": LINEAGE,
            "reason": "TRADES",
            "slot_start_ns": SLOT_NS,
            "status_quo_id": STATUS_QUO_ID,
            "window_end_ns": SLOT_NS,
            "window_start_ns": WINDOW_START_NS,
        },
    )
    assert trades.study_id.startswith("rts_")
    assert len(trades.study_id) == 30
    throttle = _built(
        module, at_ns=WEDNESDAY_NS, last_run_ns=USED_RUN_NS, new_trades=0, throttle=True
    )
    assert throttle.study_id == content_id(
        "rts_",
        {
            "candidate_ids": list(GRID_IDS),
            "design": PLAN_DESIGN_FIELDS,
            "lineage_id": LINEAGE,
            "reason": "THROTTLE",
            "slot_start_ns": SLOT_NS,
            "status_quo_id": STATUS_QUO_ID,
            "window_end_ns": WEDNESDAY_NS,
            "window_start_ns": WEDNESDAY_NS - 365 * NS_PER_DAY,
        },
    )


def to_payload_is_the_id_payload(module: ModuleType) -> None:
    """The public ``to_payload()`` is exactly the payload the study id hashes, read afresh."""
    trades = _built(module)
    payload = trades.to_payload()
    assert payload == {
        "candidate_ids": list(GRID_IDS),
        "design": PLAN_DESIGN_FIELDS,
        "lineage_id": LINEAGE,
        "reason": "TRADES",
        "slot_start_ns": SLOT_NS,
        "status_quo_id": STATUS_QUO_ID,
        "window_end_ns": SLOT_NS,
        "window_start_ns": WINDOW_START_NS,
    }
    assert trades.study_id == content_id("rts_", payload)
    # A THROTTLE without a slot (only a record built by hand has none) writes null.
    no_slot = module.RetuneStudyPlan(
        **{**RECORD, "reason": THROTTLE, "slot_start_ns": None, "window_end_ns": WEDNESDAY_NS}
    )
    no_slot_payload = no_slot.to_payload()
    assert no_slot_payload["slot_start_ns"] is None
    assert no_slot.study_id == content_id("rts_", no_slot_payload)
    # Each read is a new object: changing one read changes neither the plan nor its id.
    payload["lineage_id"] = "crp1_other"
    assert trades.to_payload()["lineage_id"] == LINEAGE
    assert trades.study_id == content_id("rts_", {**payload, "lineage_id": LINEAGE})


def every_field_moves_the_study_id(module: ModuleType) -> None:
    """Each field changed alone gives another id; the same values give the same id."""
    base = _built(module)
    throttled = replace(base, reason=THROTTLE)
    variants = (
        base,
        replace(base, lineage_id="crp1_other"),
        replace(base, reason=QUIET_DAYS),
        throttled,
        replace(throttled, slot_start_ns=SLOT_NS - WEEK_NS),
        replace(throttled, slot_start_ns=None),
        replace(throttled, window_end_ns=SLOT_NS + 1),
        replace(base, design=RetuneStudyDesign(window_days=364)),
        replace(base, design=RetuneStudyDesign(cpcv_groups=12)),
        replace(base, design=RetuneStudyDesign(cpcv_test_groups=3)),
        replace(base, design=RetuneStudyDesign(cscv_blocks=10)),
        replace(base, design=RetuneStudyDesign(max_candidates=27)),
        replace(base, design=RetuneStudyDesign(stress_multiple=Decimal(3))),
        replace(base, candidate_ids=tuple(reversed(GRID_IDS))),
        replace(base, status_quo_id=GRID_IDS[0]),
    )
    assert len({plan.study_id for plan in variants}) == len(variants)
    assert len(set(variants)) == len(variants)
    assert replace(base).study_id == base.study_id
    # 2.00 and 2.0 are one canonical decimal: an equal plan with the same id.
    same = replace(base, design=RetuneStudyDesign(stress_multiple=Decimal("2.00")))
    assert same == base
    assert same.study_id == base.study_id


def the_status_quo_tells_clipped_grids_apart(module: ModuleType) -> None:
    """Open decision 3: the same ids in the same order with another status quo are another id."""
    at_low = _built(module, axes=LOW_AXES)
    at_high = _built(module, axes=HIGH_AXES)
    assert at_low.candidate_ids == at_high.candidate_ids
    assert len(at_low.candidate_ids) == 2
    assert at_low.status_quo_id == at_low.candidate_ids[0]
    assert at_high.status_quo_id == at_high.candidate_ids[1]
    assert at_low.study_id != at_high.study_id


def the_record_checks_its_reason_and_slot(module: ModuleType) -> None:
    """A due reason; TRADES and QUIET_DAYS end at their slot; a THROTTLE slot is not later."""
    error = module.RetuneStudyPlanError
    assert _record(module, reason="TRADES") == Refused(TypeError, "reason must be a RetuneReason")
    for reason in (NOT_ENOUGH, SLOT_ALREADY_RUN, NOT_SLOT):
        assert _record(module, reason=reason) == Refused(
            error, f"a study plan needs a due reason, not {reason.value}"
        )
    for reason in (TRADES, QUIET_DAYS):
        assert type(_record(module, reason=reason)) is module.RetuneStudyPlan
        assert _record(module, reason=reason, slot_start_ns=None) == Refused(
            error, f"a {reason.value} study needs its slot start"
        )
        for end in (SLOT_NS - 1, SLOT_NS + 1):
            assert _record(module, reason=reason, window_end_ns=end) == Refused(
                error, f"a {reason.value} study window ends at its slot start"
            )
    throttle = {"reason": THROTTLE, "window_end_ns": WEDNESDAY_NS}
    for slot in (SLOT_NS, None, WEDNESDAY_NS):
        assert type(_record(module, slot_start_ns=slot, **throttle)) is module.RetuneStudyPlan
    assert _record(module, slot_start_ns=WEDNESDAY_NS + 1, **throttle) == Refused(
        error, "the slot starts after the study window ends"
    )


def the_record_checks_its_window(module: ModuleType) -> None:
    """window_end_ns and slot_start_ns are exact ints of 0..year 9999; the design is exact."""
    error = module.RetuneStudyPlanError
    # Inclusive UTC end: 9999-12-31T23:59:59.999999999Z; inputs do not follow the subject bound.
    assert MAX_TS_UTC_NS == 253_402_300_799_999_999_999
    out_of_range = "must be in 0..253402300799999999999"
    no_slot = {"reason": THROTTLE, "slot_start_ns": None}
    for value, name in ((True, "bool"), (float(SLOT_NS), "float"), (None, "NoneType")):
        assert _record(module, window_end_ns=value, **no_slot) == Refused(
            TypeError, f"window_end_ns must be an int, not {name}"
        )
    assert (
        type(_record(module, window_end_ns=253_402_300_799_999_999_999, **no_slot))
        is module.RetuneStudyPlan
    )
    for value in (-1, 253_402_300_800_000_000_000):
        assert _record(module, window_end_ns=value, **no_slot) == Refused(
            error, f"window_end_ns {out_of_range}"
        )
    for design in (LooseDesign(), None, PLAN_DESIGN_FIELDS):
        assert _record(module, design=design) == Refused(
            TypeError, "design must be a RetuneStudyDesign"
        )
    throttle = {"reason": THROTTLE, "window_end_ns": WEDNESDAY_NS}
    assert type(_record(module, slot_start_ns=0, **throttle)) is module.RetuneStudyPlan
    assert _record(module, slot_start_ns=True, **throttle) == Refused(
        TypeError, "slot_start_ns must be an int, not bool"
    )
    assert _record(module, slot_start_ns=-1, **throttle) == Refused(
        error, f"slot_start_ns {out_of_range}"
    )


def the_record_checks_its_roster(module: ModuleType) -> None:
    """A tuple of distinct rtc_ ids, and a status quo among them; an empty roster has none."""
    error = module.RetuneStudyPlanError
    assert _record(module, candidate_ids=list(GRID_IDS)) == Refused(
        TypeError, "candidate_ids must be a tuple, not list"
    )
    assert _record(module, candidate_ids=(*GRID_IDS, 5)) == Refused(
        TypeError, "a candidate id must be a str, not int"
    )
    assert _record(module, candidate_ids=("xyz_A", *GRID_IDS)) == Refused(
        error, "not a candidate id: 'xyz_A'"
    )
    assert _record(module, candidate_ids=(*GRID_IDS, GRID_IDS[0])) == Refused(
        error, "a candidate id is planned twice"
    )
    for candidate_id in GRID_IDS:
        assert type(_record(module, status_quo_id=candidate_id)) is module.RetuneStudyPlan
    unplanned = Refused(error, "the status quo is not a planned candidate")
    assert _record(module, status_quo_id="rtc_NOT_PLANNED") == unplanned
    assert _record(module, candidate_ids=()) == unplanned
    assert _record(module, status_quo_id=None) == Refused(
        TypeError, "status_quo_id must be a str, not NoneType"
    )


def the_candidate_cap_is_the_designs(module: ModuleType) -> None:
    """At most design.max_candidates ids: 3 are accepted under a cap of 3, 4 are refused."""
    capped = RetuneStudyDesign(max_candidates=3)
    first = {"design": capped, "status_quo_id": GRID_IDS[0]}
    assert type(_record(module, candidate_ids=GRID_IDS[:3], **first)) is module.RetuneStudyPlan
    assert _record(module, candidate_ids=GRID_IDS[:4], **first) == Refused(
        module.RetuneStudyPlanError, "4 candidates exceed the design's max_candidates 3"
    )


def plan_retune_study_refuses_more_candidates_than_the_cap(module: ModuleType) -> None:
    """Step 4: a grid over the design's cap is refused, shown with a supplier that ignores it.

    With honest suppliers the cap cannot be passed (the grid policy equals the design and
    ``retune_grid`` refuses more), so the control substitutes ``retune_grid`` by one that applies
    the plan's 3**4 policy whatever policy it is given.
    """
    nine: dict[str, object] = {
        "design": RetuneStudyDesign(max_candidates=9),
        "grid_policy": RetuneGridPolicy(max_params=2, max_candidates=9),
    }
    assert _plan(module, axes=FOUR_AXES[:3], **nine) == Refused(
        RetuneGridError, "a grid has 1 to 2 axes, not 3"
    )
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(module, "retune_grid", _plan_wide_grid)
        assert _built(module, axes=FOUR_AXES[:2], **nine).trial_count == 9
        assert _plan(module, axes=FOUR_AXES[:3], **nine) == Refused(
            module.RetuneStudyPlanError, "27 candidates exceed the design's max_candidates 9"
        )


def the_full_roster_is_returned_in_plan_order(module: ModuleType) -> None:
    """Exactly the planned ids, each once, in any order or form: the plan order comes back."""
    plan = _built(module)
    assert _roster(module, plan, GRID_IDS) == GRID_IDS
    assert _roster(module, plan, list(reversed(GRID_IDS))) == GRID_IDS
    assert _roster(module, plan, iter(GRID_IDS[::-1])) == GRID_IDS


def a_dropped_trial_is_named_missing(module: ModuleType) -> None:
    """A trial whose evaluation failed and was dropped: the roster refuses and names it."""
    plan = _built(module)
    failed = GRID_IDS[3]
    evaluated = tuple(candidate_id for candidate_id in GRID_IDS if candidate_id != failed)
    assert _roster(module, plan, evaluated) == RosterRefusal(
        (failed,), (), (), _roster_message(plan, missing=_listed((failed,)))
    )
    assert _roster(module, plan, ()) == RosterRefusal(
        GRID_IDS, (), (), _roster_message(plan, missing=_listed(GRID_IDS))
    )


def an_unplanned_trial_is_named_foreign(module: ModuleType) -> None:
    """An id the plan never registered (another grid's, or any text) is foreign."""
    plan = _built(module)
    stray = retune_grid((_axis("z", "1", "1", "0", "2"),)).candidates[0].candidate_id
    assert stray not in GRID_IDS
    assert _roster(module, plan, (*GRID_IDS, stray)) == RosterRefusal(
        (), (stray,), (), _roster_message(plan, foreign=_listed((stray,)))
    )
    both = ("rtc_UNPLANNED", stray)
    assert _roster(module, plan, (*both, *GRID_IDS)) == RosterRefusal(
        (), both, (), _roster_message(plan, foreign=_listed(both))
    )


def a_repeated_trial_is_named_repeated(module: ModuleType) -> None:
    """An id given twice is repeated; a repeated foreign id is foreign and repeated."""
    plan = _built(module)
    twice = GRID_IDS[0]
    assert _roster(module, plan, (*GRID_IDS, twice)) == RosterRefusal(
        (), (), (twice,), _roster_message(plan, repeated=_listed((twice,)))
    )
    # All three kinds at once; each kind in the order its ids first occur.
    mixed = (*GRID_IDS[1:], "rtc_X", "rtc_X", GRID_IDS[2])
    repeated = (GRID_IDS[2], "rtc_X")
    assert _roster(module, plan, mixed) == RosterRefusal(
        (GRID_IDS[0],),
        ("rtc_X",),
        repeated,
        _roster_message(
            plan,
            missing=_listed((GRID_IDS[0],)),
            foreign=_listed(("rtc_X",)),
            repeated=_listed(repeated),
        ),
    )


def a_roster_refusal_names_a_bounded_list(module: ModuleType) -> None:
    """The message names at most 10 ids of a kind, each cut to 40 characters; all are kept."""
    plan = _built(module)
    ten = tuple(f"rtc_F{index:02d}" for index in range(10))
    assert _roster(module, plan, (*GRID_IDS, *ten)) == RosterRefusal(
        (), ten, (), _roster_message(plan, foreign=_listed(ten))
    )
    eleven = (*ten, "rtc_F10")
    shown = ", ".join(repr(text) for text in ten)
    assert _roster(module, plan, (*GRID_IDS, *eleven)) == RosterRefusal(
        (), eleven, (), _roster_message(plan, foreign=f"11 ({shown} and 1 more)")
    )
    long_id = "rtc_" + "Q" * 96
    assert _roster(module, plan, (*GRID_IDS, long_id)) == RosterRefusal(
        (), (long_id,), (), _roster_message(plan, foreign="1 ('rtc_" + "Q" * 36 + "')")
    )


def the_roster_check_refuses_wrong_types(module: ModuleType) -> None:
    """The plan is exactly the class; the roster is a collection of exact str ids."""
    plan = _built(module)
    not_a_plan = Refused(TypeError, "plan must be a RetuneStudyPlan")
    assert _roster(module, object(), GRID_IDS) == not_a_plan
    assert _roster(module, _not_due(module, NOT_ENOUGH, SLOT_NS), GRID_IDS) == not_a_plan
    assert _roster(module, plan, GRID_IDS[0]) == Refused(
        TypeError, "candidate_ids must be a collection of ids, not one str"
    )
    assert _roster(module, plan, (*GRID_IDS[:8], 7)) == Refused(
        TypeError, "a candidate id must be a str, not int"
    )
    assert _roster(module, plan, (*GRID_IDS, None)) == Refused(
        TypeError, "a candidate id must be a str, not NoneType"
    )


def the_not_due_answer_checks_itself(module: ModuleType) -> None:
    """A not-due reason; NOT_SLOT exactly has no slot; the slot is an exact int in range."""
    error = module.RetuneStudyPlanError
    no_slot = Refused(error, "NOT_SLOT, and only NOT_SLOT, has no slot")
    for reason in (NOT_ENOUGH, SLOT_ALREADY_RUN):
        assert type(_not_due(module, reason, SLOT_NS)) is module.RetuneNotDue
        assert _not_due(module, reason, None) == no_slot
    assert type(_not_due(module, NOT_SLOT, None)) is module.RetuneNotDue
    assert _not_due(module, NOT_SLOT, SLOT_NS) == no_slot
    for reason in (THROTTLE, TRADES, QUIET_DAYS):
        assert _not_due(module, reason, SLOT_NS) == Refused(
            error, f"{reason.value} is a due reason"
        )
    assert _not_due(module, "NOT_ENOUGH", SLOT_NS) == Refused(
        TypeError, "reason must be a RetuneReason"
    )
    assert _not_due(module, NOT_ENOUGH, slot_start_ns=True) == Refused(
        TypeError, "slot_start_ns must be an int, not bool"
    )
    assert _not_due(module, NOT_ENOUGH, -1) == Refused(
        error, "slot_start_ns must be in 0..253402300799999999999"
    )


# Each changed field alone, with the refusal of the supplier that owns it (types are exact).
PASSED_THROUGH: Final = (
    ({"at_ns": True}, Refused(TypeError, "at_ns must be an int, not bool")),
    ({"at_ns": float(SLOT_NS)}, Refused(TypeError, "at_ns must be an int, not float")),
    ({"last_run_ns": False}, Refused(TypeError, "last_run_ns must be an int, not bool")),
    ({"new_trades": True}, Refused(TypeError, "new_trades must be an int, not bool")),
    ({"throttle": 1}, Refused(TypeError, "throttle must be a bool")),
    ({"throttle": None}, Refused(TypeError, "throttle must be a bool")),
    ({"design": LooseDesign()}, Refused(TypeError, "design must be a RetuneStudyDesign")),
    (
        {"grid_policy": LooseGridPolicy()},
        Refused(TypeError, "grid_policy must be a RetuneGridPolicy"),
    ),
    (
        {"schedule_policy": LooseSchedulePolicy()},
        Refused(TypeError, "schedule_policy must be a RetuneSchedulePolicy"),
    ),
    ({"schedule_policy": None}, Refused(TypeError, "policy must be a RetuneSchedulePolicy")),
    ({"axes": (AXES[0], "b")}, Refused(RetuneGridError, "every axis must be a RetuneAxis")),
)


def wrong_types_are_refused_by_their_owner(module: ModuleType) -> None:
    """A bool is never an int, a subclass is never the class; the plan passes values unchanged."""
    assert type(_plan(module)) is module.RetuneStudyPlan
    for changes, refusal in PASSED_THROUGH:
        assert _plan(module, **changes) == refusal


def the_answers_are_frozen(module: ModuleType) -> None:
    """A plan and a not-due answer are immutable: assigning a field is refused."""
    plan = _built(module)
    outcome = _outcome(partial(setattr, plan, "lineage_id", "crp1_other"))
    assert isinstance(outcome, Refused)
    assert outcome.error is FrozenInstanceError
    assert plan.lineage_id == LINEAGE
    not_due = _not_due(module, NOT_ENOUGH, SLOT_NS)
    outcome = _outcome(partial(setattr, not_due, "slot_start_ns", None))
    assert isinstance(outcome, Refused)
    assert outcome.error is FrozenInstanceError
    assert _not_due(module, NOT_ENOUGH, SLOT_NS) == not_due


MODULE_CONTROLS: Final[tuple[ModuleControl, ...]] = (
    due_plan_records_the_study,
    trial_count_counts_every_planned_candidate,
    slot_studies_are_idempotent_within_a_slot,
    a_throttle_study_ends_at_the_throttle,
    a_window_before_1970_is_refused,
    nothing_due_returns_the_schedule_answer_and_reads_no_axis,
    the_design_is_checked_before_the_schedule,
    the_lineage_is_checked_first,
    the_record_refuses_a_malformed_lineage,
    study_id_is_the_content_id_of_its_payload,
    to_payload_is_the_id_payload,
    every_field_moves_the_study_id,
    the_status_quo_tells_clipped_grids_apart,
    the_record_checks_its_reason_and_slot,
    the_record_checks_its_window,
    the_record_checks_its_roster,
    the_candidate_cap_is_the_designs,
    plan_retune_study_refuses_more_candidates_than_the_cap,
    the_full_roster_is_returned_in_plan_order,
    a_dropped_trial_is_named_missing,
    an_unplanned_trial_is_named_foreign,
    a_repeated_trial_is_named_repeated,
    a_roster_refusal_names_a_bounded_list,
    the_roster_check_refuses_wrong_types,
    the_not_due_answer_checks_itself,
    wrong_types_are_refused_by_their_owner,
    the_answers_are_frozen,
)

_GRID_ORDER: Final = "candidate_ids=tuple(candidate.candidate_id for candidate in grid.candidates),"
_CAP_CHECK: Final = "if len(candidate_ids) > max_candidates:"
_WINDOW_CHECK: Final = "if end < design.window_ns:"
_PAYLOAD_LINES: Final = (
    ("candidate_ids", '            "candidate_ids": list(self.candidate_ids),\n'),
    (
        "design",
        (
            '            "design": {field.name: getattr(design, field.name) '
            "for field in fields(design)},\n"
        ),
    ),
    ("lineage", '            "lineage_id": self.lineage_id,\n'),
    ("reason", '            "reason": self.reason.value,\n'),
    ("slot", '            "slot_start_ns": self.slot_start_ns,\n'),
    ("status_quo", '            "status_quo_id": self.status_quo_id,\n'),
    ("window_end", '            "window_end_ns": self.window_end_ns,\n'),
    ("window_start", '            "window_start_ns": self.window_start_ns,\n'),
)
_PAYLOAD: Final = dict(_PAYLOAD_LINES)

MODULE_MUTANTS: Final = (
    pytest.param(
        due_plan_records_the_study,
        _GRID_ORDER,
        _GRID_ORDER.replace("in grid.candidates", "in reversed(grid.candidates)"),
        id="record-grid_order",
    ),
    pytest.param(
        due_plan_records_the_study,
        "status_quo_id=grid.status_quo.candidate_id,",
        "status_quo_id=grid.candidates[0].candidate_id,",
        id="record-status_quo",
    ),
    pytest.param(
        due_plan_records_the_study,
        "return self.window_end_ns - self.design.window_ns",
        "return self.window_end_ns - self.design.window_ns + 1",
        id="record-window_start",
    ),
    pytest.param(
        trial_count_counts_every_planned_candidate,
        "return len(self.candidate_ids)",
        "return len(self.candidate_ids) - 1",
        id="trials-one_short",
    ),
    pytest.param(
        slot_studies_are_idempotent_within_a_slot,
        "    return slot\n",
        "    return at_ns\n",
        id="idempotent-window_at_at_ns",
    ),
    pytest.param(
        a_throttle_study_ends_at_the_throttle,
        "if due.reason is RetuneReason.THROTTLE or slot is None:",
        "if slot is None:",
        id="throttle-window_at_slot",
    ),
    pytest.param(
        a_window_before_1970_is_refused,
        _WINDOW_CHECK,
        "if end < design.window_ns - 1:",
        id="window-one_ns_before_1970",
    ),
    pytest.param(
        a_window_before_1970_is_refused,
        _WINDOW_CHECK,
        "if end <= design.window_ns:",
        id="window-start_at_0_refused",
    ),
    pytest.param(
        nothing_due_returns_the_schedule_answer_and_reads_no_axis,
        "    if not due.due:\n",
        "    retune_grid(axes, grid_policy)\n    if not due.due:\n",
        id="not_due-grid_built_first",
    ),
    pytest.param(
        nothing_due_returns_the_schedule_answer_and_reads_no_axis,
        "return RetuneNotDue(reason=due.reason, slot_start_ns=due.slot_start_ns)",
        "return RetuneNotDue(reason=RetuneReason.NOT_ENOUGH, slot_start_ns=due.slot_start_ns)",
        id="not_due-reason_not_verbatim",
    ),
    pytest.param(
        the_design_is_checked_before_the_schedule,
        "    check_design_consistency(design, grid_policy=grid_policy, "
        "schedule_policy=schedule_policy)\n",
        "",
        id="design-unchecked",
    ),
    pytest.param(
        the_lineage_is_checked_first,
        "lineage = _require_lineage(lineage_id)",
        "lineage = lineage_id",
        id="lineage-unchecked_in_plan",
    ),
    pytest.param(
        the_lineage_is_checked_first,
        "if not is_lineage_id(lineage_id):",
        "if not lineage_id:",
        id="lineage-grammar",
    ),
    pytest.param(
        the_lineage_is_checked_first,
        "if type(lineage_id) is not str:",
        "if lineage_id is None:",
        id="lineage-type",
    ),
    pytest.param(
        the_record_refuses_a_malformed_lineage,
        "_require_lineage(self.lineage_id)",
        "None",
        id="lineage-unchecked_in_record",
    ),
    *(
        pytest.param(study_id_is_the_content_id_of_its_payload, line, "", id=f"payload-no_{name}")
        for name, line in _PAYLOAD_LINES
    ),
    pytest.param(
        study_id_is_the_content_id_of_its_payload,
        "for field in fields(design)}",
        "for field in fields(design)[1:]}",
        id="payload-design_field_dropped",
    ),
    pytest.param(
        study_id_is_the_content_id_of_its_payload,
        'STUDY_ID_PREFIX: Final = "rts_"',
        'STUDY_ID_PREFIX: Final = "rtx_"',
        id="payload-prefix",
    ),
    pytest.param(
        to_payload_is_the_id_payload,
        "return content_id(STUDY_ID_PREFIX, self.to_payload())",
        'return content_id(STUDY_ID_PREFIX, {**self.to_payload(), "seed": 0})',
        id="to_payload-not_the_id_payload",
    ),
    pytest.param(
        to_payload_is_the_id_payload,
        '"slot_start_ns": self.slot_start_ns,',
        '"slot_start_ns": self.slot_start_ns or 0,',
        id="to_payload-no_slot_written_as_0",
    ),
    pytest.param(every_field_moves_the_study_id, _PAYLOAD["lineage"], "", id="moves-lineage"),
    pytest.param(every_field_moves_the_study_id, _PAYLOAD["reason"], "", id="moves-reason"),
    pytest.param(every_field_moves_the_study_id, _PAYLOAD["slot"], "", id="moves-slot"),
    pytest.param(every_field_moves_the_study_id, _PAYLOAD["design"], "", id="moves-design"),
    pytest.param(
        every_field_moves_the_study_id, _PAYLOAD["candidate_ids"], "", id="moves-candidate_ids"
    ),
    pytest.param(
        the_status_quo_tells_clipped_grids_apart,
        _PAYLOAD["status_quo"],
        "",
        id="clipped-status_quo_not_in_id",
    ),
    pytest.param(
        the_status_quo_tells_clipped_grids_apart,
        "status_quo_id=grid.status_quo.candidate_id,",
        "status_quo_id=grid.candidates[0].candidate_id,",
        id="clipped-first_as_status_quo",
    ),
    pytest.param(
        the_record_checks_its_reason_and_slot,
        "if type(reason) is not RetuneReason:",
        "if reason is None:",
        id="reason-type",
    ),
    pytest.param(
        the_record_checks_its_reason_and_slot,
        "if reason not in DUE_REASONS:",
        "if reason not in DUE_REASONS | {RetuneReason.NOT_ENOUGH}:",
        id="reason-not_due_accepted",
    ),
    pytest.param(
        the_record_checks_its_reason_and_slot,
        "        if reason is not RetuneReason.THROTTLE:",
        "        if reason is RetuneReason.QUIET_DAYS:",
        id="slot-trades_without_slot",
    ),
    pytest.param(
        the_record_checks_its_reason_and_slot,
        "if reason in _SLOT_ANCHORED and slot != window_end_ns:",
        "if reason in _SLOT_ANCHORED and slot > window_end_ns:",
        id="slot-trades_window_after_slot",
    ),
    pytest.param(
        the_record_checks_its_reason_and_slot,
        "    if slot > window_end_ns:",
        "    if slot > window_end_ns + 1:",
        id="slot-throttle_slot_after_end",
    ),
    pytest.param(
        the_record_checks_its_window,
        'end = _require_ns("window_end_ns", window_end_ns)',
        "end = window_end_ns",
        id="window-end_unchecked",
    ),
    pytest.param(
        the_record_checks_its_window,
        "if not 0 <= value <= MAX_TS_UTC_NS:",
        "if not 0 <= value:",
        id="window-no_upper_bound",
    ),
    pytest.param(
        the_record_checks_its_window,
        "if type(value) is not int:",
        "if value is None:",
        id="window-bool_as_int",
    ),
    pytest.param(
        the_record_checks_its_window,
        "if type(design) is not RetuneStudyDesign:",
        "if design is None:",
        id="window-design_subclass",
    ),
    pytest.param(
        the_record_checks_its_window,
        'slot = _require_ns("slot_start_ns", slot_start_ns)',
        "slot = slot_start_ns",
        id="window-slot_unchecked",
    ),
    pytest.param(
        the_record_checks_its_roster,
        "if type(candidate_ids) is not tuple:",
        "if candidate_ids is None:",
        id="roster-list_accepted",
    ),
    pytest.param(
        the_record_checks_its_roster,
        "for candidate_id in candidate_ids:\n        if type(candidate_id) is not str:",
        "for candidate_id in candidate_ids:\n        if candidate_id is None:",
        id="roster-int_id",
    ),
    pytest.param(
        the_record_checks_its_roster,
        "if not candidate_id.startswith(CANDIDATE_ID_PREFIX):",
        "if not candidate_id:",
        id="roster-prefix",
    ),
    pytest.param(
        the_record_checks_its_roster,
        "if len(set(candidate_ids)) != len(candidate_ids):",
        "if len(set(candidate_ids)) > len(candidate_ids):",
        id="roster-twice",
    ),
    pytest.param(
        the_record_checks_its_roster,
        "if type(status_quo_id) is not str:",
        "if status_quo_id is False:",
        id="roster-status_quo_type",
    ),
    pytest.param(
        the_record_checks_its_roster,
        "if status_quo_id not in candidate_ids:",
        "if not status_quo_id:",
        id="roster-status_quo_unplanned",
    ),
    pytest.param(
        the_candidate_cap_is_the_designs,
        _CAP_CHECK,
        "if len(candidate_ids) > max_candidates + 1:",
        id="cap-one_over",
    ),
    pytest.param(
        the_candidate_cap_is_the_designs,
        "_check_roster(self.candidate_ids, self.status_quo_id, self.design.max_candidates)",
        "_check_roster(self.candidate_ids, self.status_quo_id, 81)",
        id="cap-not_the_designs",
    ),
    pytest.param(
        plan_retune_study_refuses_more_candidates_than_the_cap,
        _CAP_CHECK,
        "if False:",
        id="cap-removed",
    ),
    pytest.param(
        the_full_roster_is_returned_in_plan_order,
        "    return plan.candidate_ids\n",
        "    return given\n",
        id="full-given_order",
    ),
    pytest.param(
        a_dropped_trial_is_named_missing,
        "missing = tuple(name for name in plan.candidate_ids if name not in counts)",
        "missing = ()",
        id="missing-ignored",
    ),
    pytest.param(
        a_dropped_trial_is_named_missing,
        "self.missing = missing",
        "self.missing = foreign",
        id="missing-attribute",
    ),
    pytest.param(
        an_unplanned_trial_is_named_foreign,
        "foreign = tuple(name for name in counts if name not in planned)",
        "foreign = ()",
        id="foreign-ignored",
    ),
    pytest.param(
        a_repeated_trial_is_named_repeated,
        "if seen > 1)",
        "if seen > 2)",
        id="repeated-twice_ignored",
    ),
    pytest.param(
        a_repeated_trial_is_named_repeated,
        "if missing or foreign or duplicates:",
        "if missing or foreign:",
        id="repeated-not_refused",
    ),
    pytest.param(
        a_roster_refusal_names_a_bounded_list,
        "NAMED_IDS_MAX: Final = 10",
        "NAMED_IDS_MAX: Final = 11",
        id="bounded-eleven_named",
    ),
    pytest.param(
        a_roster_refusal_names_a_bounded_list,
        "ID_TEXT_MAX: Final = 40",
        "ID_TEXT_MAX: Final = 41",
        id="bounded-id_cut",
    ),
    pytest.param(
        a_roster_refusal_names_a_bounded_list,
        'more = f" and {rest} more" if rest > 0 else ""',
        'more = f" and {rest} more" if rest > 1 else ""',
        id="bounded-one_more_unsaid",
    ),
    pytest.param(
        a_roster_refusal_names_a_bounded_list,
        '        return "0"\n',
        '        return "0 ()"\n',
        id="bounded-empty_kind",
    ),
    pytest.param(
        the_roster_check_refuses_wrong_types,
        "if type(plan) is not RetuneStudyPlan:",
        "if plan is None:",
        id="types-plan",
    ),
    pytest.param(
        the_roster_check_refuses_wrong_types,
        "if isinstance(candidate_ids, str):",
        "if candidate_ids is None:",
        id="types-one_str",
    ),
    pytest.param(
        the_roster_check_refuses_wrong_types,
        "for candidate_id in given:\n        if type(candidate_id) is not str:",
        "for candidate_id in given:\n        if candidate_id is None:",
        id="types-int_id",
    ),
    pytest.param(
        the_not_due_answer_checks_itself,
        "if type(self.reason) is not RetuneReason:",
        "if self.reason is None:",
        id="not_due-reason_type",
    ),
    pytest.param(
        the_not_due_answer_checks_itself,
        "if self.reason in DUE_REASONS:",
        "if self.reason is RetuneReason.THROTTLE:",
        id="not_due-due_reason",
    ),
    pytest.param(
        the_not_due_answer_checks_itself,
        "if (self.slot_start_ns is None) != (self.reason is RetuneReason.NOT_SLOT):",
        "if self.slot_start_ns is None and self.reason is not RetuneReason.NOT_SLOT:",
        id="not_due-not_slot_with_slot",
    ),
    pytest.param(
        the_not_due_answer_checks_itself,
        '_require_ns("slot_start_ns", self.slot_start_ns)',
        "None",
        id="not_due-slot_unchecked",
    ),
    pytest.param(
        wrong_types_are_refused_by_their_owner,
        "throttle=throttle,",
        "throttle=bool(throttle),",
        id="types-throttle_coerced",
    ),
    pytest.param(
        wrong_types_are_refused_by_their_owner,
        "new_trades=new_trades,",
        "new_trades=int(new_trades),",
        id="types-trades_coerced",
    ),
    pytest.param(
        the_answers_are_frozen,
        "@dataclass(frozen=True, slots=True, kw_only=True)\nclass RetuneStudyPlan:",
        "@dataclass(frozen=False, slots=True, kw_only=True)\nclass RetuneStudyPlan:",
        id="frozen-plan",
    ),
    pytest.param(
        the_answers_are_frozen,
        "@dataclass(frozen=True, slots=True, kw_only=True)\nclass RetuneNotDue:",
        "@dataclass(frozen=False, slots=True, kw_only=True)\nclass RetuneNotDue:",
        id="frozen-not_due",
    ),
)


# --- text controls: each reads the real source ---------------------------------------------------


def _imports(text: str) -> dict[str, set[str]]:
    """Each imported module of ``text`` and the names taken from it (empty for ``import m``)."""
    found: dict[str, set[str]] = {}
    for node in ast.walk(ast.parse(text)):
        if isinstance(node, ast.Import):
            for alias in node.names:
                found.setdefault(alias.name, set())
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0
            found.setdefault(node.module or "", set()).update(alias.name for alias in node.names)
    return found


def imports_only_its_suppliers(text: str) -> None:
    """The slice rule: the stdlib, the three re-tune siblings, is_lineage_id and content_id."""
    imported = _imports(text)
    assert set(imported) == ALLOWED_IMPORTS
    assert imported["trader_domain.canonical_json"] == {"content_id"}
    assert imported["trader_domain.plan_vocab"] == {"is_lineage_id"}
    for name in imported:
        assert not any(word in name for word in FORBIDDEN_IMPORT_WORDS), name


def exact_and_pure(text: str) -> None:
    """No float literal, no true division, no clock, no randomness, no file or OS access."""
    tree = ast.parse(text)
    for node in ast.walk(tree):
        assert not (isinstance(node, ast.Constant) and type(node.value) is float), node.lineno
        assert not isinstance(node, ast.Div)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            assert node.func.id not in {"open", "eval", "exec", "__import__"}
    assert IMPURE_MODULES.isdisjoint(_imports(text))


def docstring_records_the_window_decision(text: str) -> None:
    """Open decision 1 is written down: where each kind of study window ends, and the id."""
    doc = ast.get_docstring(ast.parse(text))
    assert doc is not None
    flat = " ".join(doc.split())
    assert "For TRADES and QUIET_DAYS the window ends at the slot start" in flat
    assert "``at_ns`` is neither in the plan nor in its id" in flat
    assert "For THROTTLE the window ends at ``at_ns``" in flat
    assert "``at_ns`` is part of the id" in flat


TEXT_CONTROLS: Final[tuple[TextControl, ...]] = (
    imports_only_its_suppliers,
    exact_and_pure,
    docstring_records_the_window_decision,
)

_VOCAB_IMPORT: Final = "from trader_domain.plan_vocab import is_lineage_id\n"

TEXT_MUTANTS: Final = (
    pytest.param(
        imports_only_its_suppliers,
        _VOCAB_IMPORT,
        _VOCAB_IMPORT + "from trader_domain import lab_stats\n",
        id="imports-p12_kernel",
    ),
    pytest.param(
        imports_only_its_suppliers,
        _VOCAB_IMPORT,
        _VOCAB_IMPORT + "from trader_domain.lab_retune_gate import RetuneGateError\n",
        id="imports-gate",
    ),
    pytest.param(
        imports_only_its_suppliers,
        "from trader_domain.canonical_json import content_id\n",
        "from trader_domain.canonical_json import canonical_sha256, content_id\n",
        id="imports-more_than_content_id",
    ),
    pytest.param(
        exact_and_pure,
        "NAMED_IDS_MAX: Final = 10",
        "NAMED_IDS_MAX: Final = 10.0",
        id="pure-float_constant",
    ),
    pytest.param(
        exact_and_pure,
        "return len(self.candidate_ids)",
        "return int(len(self.candidate_ids) / 1)",
        id="pure-true_division",
    ),
    pytest.param(
        exact_and_pure,
        "from typing import Final\n",
        "from typing import Final\nimport random\n",
        id="pure-randomness",
    ),
    pytest.param(
        docstring_records_the_window_decision,
        "For THROTTLE the window ends at ``at_ns``",
        "For THROTTLE the window ends at the slot start",
        id="doc-throttle",
    ),
    pytest.param(
        docstring_records_the_window_decision,
        "``at_ns`` is neither in the plan nor in its id",
        "``at_ns`` is in the plan and in its id",
        id="doc-slot_study",
    ),
)


# --- the tests ----------------------------------------------------------------------------------


def _control_id(control: object) -> str:
    return str(getattr(control, "__name__", control))


def test_the_literal_instants_are_the_utc_dates_they_claim() -> None:
    slot = utc_datetime_from_ns(SLOT_NS)
    assert slot == datetime(2026, 1, 4, 1, tzinfo=UTC)
    assert slot.weekday() == SUNDAY
    assert utc_datetime_from_ns(WEDNESDAY_NS) == datetime(2026, 1, 7, 12, tzinfo=UTC)
    assert utc_datetime_from_ns(EARLIER_RUN_NS) == datetime(2025, 12, 30, 9, tzinfo=UTC)
    assert utc_datetime_from_ns(WINDOW_START_NS) == datetime(2025, 1, 4, 1, tzinfo=UTC)
    assert SLOT_NS - WINDOW_START_NS == 365 * NS_PER_DAY
    assert utc_datetime_from_ns(QUIET_SLOT_NS) == datetime(2026, 2, 1, 1, tzinfo=UTC)
    assert utc_datetime_from_ns(POLICY.first_slot_ns) == datetime(1970, 1, 4, 1, tzinfo=UTC)
    assert WEEK_NS == SHORT_DESIGN.window_ns == 604_800 * NS_PER_S


def test_the_fixture_grids_are_what_the_controls_assume() -> None:
    assert len(GRID_IDS) == len(set(GRID_IDS)) == 9
    assert GRID.candidates[4].offsets == (0, 0)
    assert GRID_IDS[4] == STATUS_QUO_ID
    assert [candidate.offsets for candidate in retune_grid(LOW_AXES).candidates] == [(0,), (1,)]
    assert [candidate.offsets for candidate in retune_grid(HIGH_AXES).candidates] == [(-1,), (0,)]
    assert len(retune_grid(FOUR_AXES).candidates) == 81


@pytest.mark.parametrize("control", MODULE_CONTROLS, ids=_control_id)
def test_the_control_holds_on_the_real_module(control: ModuleControl) -> None:
    control(lab_retune_plan)


@pytest.mark.parametrize("control", TEXT_CONTROLS, ids=_control_id)
def test_the_text_control_holds_on_the_real_source(control: TextControl) -> None:
    control(_source())


@pytest.mark.parametrize(("control", "anchor", "replacement"), MODULE_MUTANTS)
def test_the_control_kills_its_mutant(
    monkeypatch: pytest.MonkeyPatch, control: ModuleControl, anchor: str, replacement: str
) -> None:
    control(lab_retune_plan)
    mutant = _mutant(monkeypatch, anchor, replacement)
    with pytest.raises(AssertionError):
        control(mutant)


@pytest.mark.parametrize(("control", "anchor", "replacement"), TEXT_MUTANTS)
def test_the_text_control_kills_its_mutant(
    control: TextControl, anchor: str, replacement: str
) -> None:
    control(_source())
    mutated = _replace_once(_source(), anchor, replacement)
    with pytest.raises(AssertionError):
        control(mutated)


def test_every_control_has_a_mutant() -> None:
    assert {row.values[0] for row in MODULE_MUTANTS} == set(MODULE_CONTROLS)
    assert {row.values[0] for row in TEXT_MUTANTS} == set(TEXT_CONTROLS)


_LAST_LINE: Final = "    return plan.candidate_ids\n"


def test_an_unchanged_copy_passes_every_control(monkeypatch: pytest.MonkeyPatch) -> None:
    # The executed copy behaves as the real module, so a kill above is the replacement's doing.
    copy = _mutant(monkeypatch, _LAST_LINE, _LAST_LINE)
    assert copy is not lab_retune_plan
    assert copy.RetuneStudyPlan is not lab_retune_plan.RetuneStudyPlan
    for control in MODULE_CONTROLS:
        control(copy)


def test_a_missing_or_repeated_anchor_is_never_a_kill(monkeypatch: pytest.MonkeyPatch) -> None:
    assert SOURCE.name == "lab_retune_plan.py"
    assert SOURCE.is_file()
    with pytest.raises(MutantNotAppliedError):
        _mutant(monkeypatch, "no such text in the module", "x")
    with pytest.raises(MutantNotAppliedError):
        _mutant(monkeypatch, "RetuneStudyPlanError", "x")


def test_a_plan_of_one_module_is_not_a_plan_of_its_copy(monkeypatch: pytest.MonkeyPatch) -> None:
    # The roster check takes exactly its own module's class: a copy's plan is a foreign class.
    copy = _mutant(monkeypatch, _LAST_LINE, _LAST_LINE)
    real = _built(lab_retune_plan)
    assert _roster(lab_retune_plan, real, GRID_IDS) == GRID_IDS
    assert _roster(copy, real, GRID_IDS) == Refused(TypeError, "plan must be a RetuneStudyPlan")


def test_clock_backstep_keeps_slot_consumed_and_builds_throttle_plan() -> None:
    calm = _plan(lab_retune_plan, last_run_ns=SLOT_NS + 1)
    assert isinstance(calm, lab_retune_plan.RetuneNotDue)
    assert calm.reason is SLOT_ALREADY_RUN
    urgent = _built(lab_retune_plan, last_run_ns=SLOT_NS + 1, throttle=True)
    assert urgent.reason is THROTTLE
    assert urgent.window_end_ns == SLOT_NS


@pytest.mark.parametrize("throttle", [False, True])
def test_none_source_event_ref_preserves_the_previous_payload_and_identity(throttle: bool) -> None:
    plan = _built(lab_retune_plan, throttle=throttle)
    explicit_none = _built(lab_retune_plan, throttle=throttle, source_event_ref=None)
    old_payload = {
        "candidate_ids": list(GRID_IDS),
        "design": PLAN_DESIGN_FIELDS,
        "lineage_id": LINEAGE,
        "reason": "THROTTLE" if throttle else "TRADES",
        "slot_start_ns": SLOT_NS,
        "status_quo_id": STATUS_QUO_ID,
        "window_end_ns": SLOT_NS,
        "window_start_ns": WINDOW_START_NS,
    }
    assert plan.source_event_ref is None
    assert canonical_bytes(plan.to_payload()) == canonical_bytes(old_payload)
    assert plan.study_id == content_id("rts_", old_payload)
    assert explicit_none == plan
    assert canonical_bytes(explicit_none.to_payload()) == canonical_bytes(old_payload)


def test_original_throttle_events_at_the_same_instant_are_distinct_studies() -> None:
    first = _built(lab_retune_plan, throttle=True, source_event_ref="learn-event-a")
    second = _built(lab_retune_plan, throttle=True, source_event_ref="learn-event-b")
    retry = _built(lab_retune_plan, throttle=True, source_event_ref="learn-event-a")
    assert first.window_end_ns == second.window_end_ns == SLOT_NS
    assert first.candidate_ids == second.candidate_ids
    assert first.study_id != second.study_id
    assert first == retry
    assert first.to_payload()["source_event_ref"] == "learn-event-a"


@pytest.mark.parametrize("reference", ["", "e" * 161])
def test_original_source_event_reference_uses_the_existing_ref_bound(reference: str) -> None:
    plan = _built(lab_retune_plan)
    with pytest.raises(lab_retune_plan.RetuneStudyPlanError, match="source_event_ref"):
        replace(plan, source_event_ref=reference)
    # Ref accepts 1..160 characters; these are independent literal boundary fixtures.
    assert replace(plan, source_event_ref="e").source_event_ref == "e"
    assert replace(plan, source_event_ref="e" * 160).source_event_ref == "e" * 160
