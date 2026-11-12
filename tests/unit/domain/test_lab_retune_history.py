"""LE12 re-tune history: a lineage's last-run fact from its completed studies (PLAN.md:1385).

Every fixture comes from the real producers: the plans from ``plan_retune_study`` at fixed literal
instants built from the anchor of the schedule and plan tests (2026-01-04T01:00:00Z =
1_767_488_400 s, a Sunday 01:00 UTC slot), the grid from ``retune_grid`` over one axis, and the
results from ``reduce_study``. The schedule's answers come from the real ``retune_due`` and
``plan_retune_study``, given the instant ``last_retune_ns`` returned. No clock is read and nothing
sleeps.

The history of the lineage crp1_pump_follow, in time order:

* PREV: a THROTTLE at 2025-12-30T09:00:00Z (a Tuesday), completed;
* SLOT: the TRADES study of the slot 2026-01-04T01:00:00Z (100 new trades), planned at the slot
  start, or late on Monday 2026-01-05T01:00:00Z (the same plan);
* AT_SLOT: a THROTTLE exactly at that slot start, another study with the same run instant;
* THROTTLED: a THROTTLE at 2026-01-10T12:00:00Z (a Saturday in the week of that slot);
* NEXT: the TRADES study of the next slot, 2026-01-11T01:00:00Z.

FOREIGN is the TRADES study of the 2026-01-04 slot for another lineage, crp2_mean_revert.

Each rule's control runs the real module on concrete input, shows the adjacent input that gives
the other answer, and names the exact refusal (class and message) of the intended guard, so a
refusal by a later unrelated guard does not pass. Each control has at least one mutant (lesson
81): an in-memory copy of the real module text with one anchored replacement, executed into a
throwaway module object (the file is never touched). The control holds on the real module and on
an unchanged copy, and fails with an AssertionError on its mutant. A missing or repeated anchor
is a ``MutantNotAppliedError``, never a kill.
"""

import ast
import sys
from collections.abc import Callable
from dataclasses import fields, replace
from datetime import UTC, datetime
from decimal import Decimal
from functools import partial
from itertools import permutations
from pathlib import Path
from types import ModuleType
from typing import Any, Final, NamedTuple

import pytest

from trader_domain import lab_retune_history
from trader_domain.clock import NS_PER_S, utc_datetime_from_ns
from trader_domain.lab_retune_design import RETUNE_STUDY_DESIGN
from trader_domain.lab_retune_gate import LabJudgement, LabVerdict, RetuneGatePolicy, StudyNumbers
from trader_domain.lab_retune_grid import RETUNE_GRID_POLICY, RetuneAxis, retune_grid
from trader_domain.lab_retune_plan import (
    ID_TEXT_MAX,
    RetuneNotDue,
    RetuneStudyPlan,
    plan_retune_study,
)
from trader_domain.lab_retune_schedule import (
    DUE_REASONS,
    NS_PER_DAY,
    NS_PER_HOUR,
    SUNDAY,
    RetuneDue,
    RetuneReason,
    RetuneSchedulePolicy,
    retune_due,
)
from trader_domain.lab_retune_study import CandidateEvaluation, RetuneStudyResult, reduce_study

type ModuleControl = Callable[[ModuleType], None]
type TextControl = Callable[[str], None]

D = Decimal
SOURCE: Final = Path(str(lab_retune_history.__file__))
MUTANT_NAME: Final = "lab_retune_history_mutant"
_REFUSALS: Final = (TypeError, ValueError, ArithmeticError, AttributeError, LookupError)

THROTTLE: Final = RetuneReason.THROTTLE
TRADES: Final = RetuneReason.TRADES
QUIET_DAYS: Final = RetuneReason.QUIET_DAYS
SLOT_ALREADY_RUN: Final = RetuneReason.SLOT_ALREADY_RUN
NOT_ENOUGH: Final = RetuneReason.NOT_ENOUGH

LINEAGE: Final = "crp1_pump_follow"
OTHER_LINEAGE: Final = "crp2_mean_revert"
WEEK_NS: Final = 7 * NS_PER_DAY
# 2026-01-04T01:00:00Z, the first Sunday 01:00 UTC of 2026 (the schedule and plan tests' anchor).
SLOT_NS: Final = 1_767_488_400 * NS_PER_S
# 2025-12-28T01:00:00Z and 2026-01-11T01:00:00Z, the slots before and after it.
PREV_SLOT_NS: Final = SLOT_NS - WEEK_NS
NEXT_SLOT_NS: Final = SLOT_NS + WEEK_NS
# 2025-12-30T09:00:00Z, a Tuesday in the previous slot's week (the earlier THROTTLE).
PREV_RUN_NS: Final = SLOT_NS - 4 * NS_PER_DAY - 16 * NS_PER_HOUR
# 2026-01-05T01:00:00Z, the Monday after the slot (a missed slot planned late).
MONDAY_NS: Final = SLOT_NS + NS_PER_DAY
# 2026-01-10T12:00:00Z, a Saturday in the week of the slot (the later THROTTLE).
THROTTLE_NS: Final = SLOT_NS + 6 * NS_PER_DAY + 11 * NS_PER_HOUR
SATURDAY: Final = 5

SCHEDULE: Final = RetuneSchedulePolicy()
# The plan's schedule with 28 quiet days: its boundary falls exactly four slots after a run.
QUIET28: Final = RetuneSchedulePolicy(quiet_days=28)

AXES: Final = (RetuneAxis("a", D("10"), D("1"), D("0"), D("100")),)
GRID: Final = retune_grid(AXES)
GRID_IDS: Final = tuple(candidate.candidate_id for candidate in GRID.candidates)
PASS_LAB: Final = LabJudgement(verdict=LabVerdict.PASS, reasons=())
# The plan values (LE12, P12 4.5 and BT13) written as literals, as in the study test.
POLICY: Final = RetuneGatePolicy(
    stress_multiple=D("2.0"), min_pbo_candidates=16, pbo_max=D("0.20"), paired_lcb_above=D("0")
)
STUDY: Final = StudyNumbers(pbo=D("0.10"), candidate_count=3, no_edge=False, cost_multiple=D("2.0"))
OBJECTIVES: Final = (D("0.01"), D("0.02"), D("0.03"))
OTHER_OBJECTIVES: Final = (D("0.01"), D("0.02"), D("0.04"))

PAIR_REFUSAL_TEXT: Final = "a completed study must be a (RetuneStudyPlan, RetuneStudyResult) pair"
EXPECTED_IMPORTS: Final = {
    "collections.abc": {"Iterable"},
    "typing": {"Final"},
    "trader_domain.lab_retune_plan": {"ID_TEXT_MAX", "RetuneStudyPlan"},
    "trader_domain.lab_retune_study": {"RetuneStudyResult"},
    "trader_domain.plan_vocab": {"is_lineage_id"},
}
IMPURE_MODULES: Final = frozenset(
    {"random", "secrets", "uuid", "time", "datetime", "os", "io", "pathlib", "trader_domain.clock"}
)


def _plan(
    *,
    at_ns: int,
    last_run_ns: int | None,
    new_trades: int,
    throttle: bool,
    lineage_id: str = LINEAGE,
) -> RetuneStudyPlan:
    """The plan ``plan_retune_study`` gives for these facts; anything else is an AssertionError."""
    plan = plan_retune_study(
        lineage_id=lineage_id,
        at_ns=at_ns,
        last_run_ns=last_run_ns,
        new_trades=new_trades,
        throttle=throttle,
        axes=AXES,
        design=RETUNE_STUDY_DESIGN,
        schedule_policy=SCHEDULE,
        grid_policy=RETUNE_GRID_POLICY,
    )
    assert type(plan) is RetuneStudyPlan, plan
    return plan


def _result(
    plan: RetuneStudyPlan, objectives: tuple[Decimal, ...] = OBJECTIVES
) -> RetuneStudyResult:
    """The genuine result ``reduce_study`` gives for ``plan``: one evaluation per candidate."""
    evaluations = [
        CandidateEvaluation(
            candidate_id=candidate_id,
            j=objective,
            paired_lcb=None if candidate_id == plan.status_quo_id else D("0.01"),
            cost_multiple=D("2.0"),
            lab=PASS_LAB,
        )
        for candidate_id, objective in zip(plan.candidate_ids, objectives, strict=True)
    ]
    return reduce_study(plan, GRID, evaluations, STUDY, POLICY)


PREV_PLAN: Final = _plan(at_ns=PREV_RUN_NS, last_run_ns=None, new_trades=0, throttle=True)
SLOT_PLAN: Final = _plan(at_ns=SLOT_NS, last_run_ns=PREV_RUN_NS, new_trades=100, throttle=False)
AT_SLOT_PLAN: Final = _plan(at_ns=SLOT_NS, last_run_ns=PREV_RUN_NS, new_trades=0, throttle=True)
THROTTLE_PLAN: Final = _plan(at_ns=THROTTLE_NS, last_run_ns=SLOT_NS, new_trades=0, throttle=True)
NEXT_PLAN: Final = _plan(
    at_ns=NEXT_SLOT_NS, last_run_ns=THROTTLE_NS, new_trades=100, throttle=False
)
FOREIGN_PLAN: Final = _plan(
    at_ns=SLOT_NS,
    last_run_ns=PREV_RUN_NS,
    new_trades=100,
    throttle=False,
    lineage_id=OTHER_LINEAGE,
)

PREV: Final = (PREV_PLAN, _result(PREV_PLAN))
SLOT: Final = (SLOT_PLAN, _result(SLOT_PLAN))
AT_SLOT: Final = (AT_SLOT_PLAN, _result(AT_SLOT_PLAN))
THROTTLED: Final = (THROTTLE_PLAN, _result(THROTTLE_PLAN))
NEXT: Final = (NEXT_PLAN, _result(NEXT_PLAN))
FOREIGN: Final = (FOREIGN_PLAN, _result(FOREIGN_PLAN))
# A second genuine result of the slot plan (another J): the same study id, another result id.
SLOT_RESULT_AGAIN: Final = _result(SLOT_PLAN, OTHER_OBJECTIVES)
# The slot result with its lineage, or its study id, replaced: the record accepts both.
SLOT_RESULT_OTHER_LINEAGE: Final = replace(SLOT[1], lineage_id=OTHER_LINEAGE)
SLOT_RESULT_LONG_LINEAGE: Final = replace(SLOT[1], lineage_id="z" * 60)
SLOT_RESULT_LONG_ID: Final = replace(SLOT[1], study_id="rts_" + "x" * 60)


class Refused(NamedTuple):
    """The refusal a call raised: its exact class and its message."""

    error: type[BaseException]
    message: str


class MutantNotAppliedError(LookupError):
    """An anchor that is missing or repeated; never an AssertionError, so never a kill."""


class LooseText(str):
    """A str subclass: not exactly a str."""

    __slots__ = ()


class LoosePlan(RetuneStudyPlan):
    """A plan subclass: not exactly the plan class."""


class LooseResult(RetuneStudyResult):
    """A result subclass: not exactly the result class."""


def _values(record: RetuneStudyPlan | RetuneStudyResult) -> dict[str, Any]:
    """Every field of a plan or result record by name."""
    return {field.name: getattr(record, field.name) for field in fields(record)}


LOOSE_PLAN: Final = LoosePlan(**_values(SLOT_PLAN))
LOOSE_RESULT: Final = LooseResult(**_values(SLOT[1]))


def _outcome(call: Callable[[], object]) -> object:
    """The value of ``call()``, or the refusal it raised."""
    try:
        value = call()
    except _REFUSALS as error:
        return Refused(type(error), str(error))
    return value


def _last(module: ModuleType, lineage_id: object, completed: object) -> object:
    """``last_retune_ns`` of ``module``, or its refusal."""
    return _outcome(partial(module.last_retune_ns, lineage_id, completed))


def _due(
    *, at_ns: int, last_run_ns: Any, new_trades: int, policy: RetuneSchedulePolicy = SCHEDULE
) -> object:
    """The real ``retune_due`` (no THROTTLE) given ``last_run_ns``, or its refusal."""
    return _outcome(
        partial(
            retune_due,
            at_ns=at_ns,
            last_run_ns=last_run_ns,
            new_trades=new_trades,
            throttle=False,
            policy=policy,
        )
    )


def _answer(reason: RetuneReason, slot_start_ns: int) -> RetuneDue:
    """The schedule answer ``reason`` for the slot that starts at ``slot_start_ns``."""
    return RetuneDue(due=reason in DUE_REASONS, reason=reason, slot_start_ns=slot_start_ns)


def _replan(*, at_ns: int, last_run_ns: Any, new_trades: int) -> object:
    """The real ``plan_retune_study`` (no THROTTLE) of the lineage, or its refusal."""
    return _outcome(
        partial(
            plan_retune_study,
            lineage_id=LINEAGE,
            at_ns=at_ns,
            last_run_ns=last_run_ns,
            new_trades=new_trades,
            throttle=False,
            axes=AXES,
            design=RETUNE_STUDY_DESIGN,
            schedule_policy=SCHEDULE,
            grid_policy=RETUNE_GRID_POLICY,
        )
    )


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


def a_completed_slot_study_uses_up_its_slot(module: ModuleType) -> None:
    """The TRADES study of slot S completed: S + 1 h is SLOT_ALREADY_RUN; without it, TRADES."""
    hour_later = SLOT_NS + NS_PER_HOUR
    last = _last(module, LINEAGE, [PREV, SLOT])
    assert _due(at_ns=hour_later, last_run_ns=last, new_trades=100) == _answer(
        SLOT_ALREADY_RUN, SLOT_NS
    )
    assert _replan(at_ns=hour_later, last_run_ns=last, new_trades=100) == RetuneNotDue(
        reason=SLOT_ALREADY_RUN, slot_start_ns=SLOT_NS
    )
    # The adjacent history: only the earlier THROTTLE completed, so the slot is still open.
    before = _last(module, LINEAGE, [PREV])
    assert _due(at_ns=hour_later, last_run_ns=before, new_trades=100) == _answer(TRADES, SLOT_NS)
    assert (last, before) == (SLOT_NS, PREV_RUN_NS)


def the_next_slot_is_due_on_trades_or_on_quiet_days_from_the_slot(module: ModuleType) -> None:
    """After the study of slot S (planned late on Monday or not): the next slots need 100 trades,
    or the quiet days counted from S itself, the end of the data that study saw."""
    last = _last(module, LINEAGE, [SLOT, PREV])
    assert _due(at_ns=NEXT_SLOT_NS, last_run_ns=last, new_trades=99) == _answer(
        NOT_ENOUGH, NEXT_SLOT_NS
    )
    assert _due(at_ns=NEXT_SLOT_NS, last_run_ns=last, new_trades=100) == _answer(
        TRADES, NEXT_SLOT_NS
    )
    # 30 quiet days: four slots after S (28 days) are not enough, five slots (35 days) are.
    four = SLOT_NS + 4 * WEEK_NS
    five = SLOT_NS + 5 * WEEK_NS
    assert _due(at_ns=four, last_run_ns=last, new_trades=0) == _answer(NOT_ENOUGH, four)
    assert _due(at_ns=five, last_run_ns=last, new_trades=0) == _answer(QUIET_DAYS, five)
    # The count starts exactly at S: 28 quiet days are due four slots after S, not three.
    three = SLOT_NS + 3 * WEEK_NS
    assert _due(at_ns=three, last_run_ns=last, new_trades=0, policy=QUIET28) == _answer(
        NOT_ENOUGH, three
    )
    assert _due(at_ns=four, last_run_ns=last, new_trades=0, policy=QUIET28) == _answer(
        QUIET_DAYS, four
    )
    # The real planner: the next slot with 100 trades is the next slot's own study.
    assert _replan(at_ns=NEXT_SLOT_NS, last_run_ns=last, new_trades=100) == NEXT_PLAN
    assert last == SLOT_NS


def a_completed_throttle_uses_up_the_slot_it_falls_in(module: ModuleType) -> None:
    """A THROTTLE completed at T (a Saturday): the slot that started before T is used up, the
    next slot is open, and the quiet days count from T, not from that slot's start."""
    later = THROTTLE_NS + NS_PER_HOUR
    last = _last(module, LINEAGE, [PREV, THROTTLED])
    assert _due(at_ns=later, last_run_ns=last, new_trades=100) == _answer(SLOT_ALREADY_RUN, SLOT_NS)
    # The adjacent history: without the THROTTLE the slot is still open at the same instant.
    before = _last(module, LINEAGE, [PREV])
    assert _due(at_ns=later, last_run_ns=before, new_trades=100) == _answer(TRADES, SLOT_NS)
    # The next slot is open: due on 100 trades, not on 99.
    assert _due(at_ns=NEXT_SLOT_NS, last_run_ns=last, new_trades=100) == _answer(
        TRADES, NEXT_SLOT_NS
    )
    assert _due(at_ns=NEXT_SLOT_NS, last_run_ns=last, new_trades=99) == _answer(
        NOT_ENOUGH, NEXT_SLOT_NS
    )
    # Five slots after S are 28 days 14 h after T (not enough); six slots are 35 days 14 h.
    five = SLOT_NS + 5 * WEEK_NS
    six = SLOT_NS + 6 * WEEK_NS
    assert _due(at_ns=five, last_run_ns=last, new_trades=0) == _answer(NOT_ENOUGH, five)
    assert _due(at_ns=six, last_run_ns=last, new_trades=0) == _answer(QUIET_DAYS, six)
    assert last == THROTTLE_NS


def the_latest_run_wins_whatever_the_order(module: ModuleType) -> None:
    """The largest run instant, in every order of the pairs, read once from an iterator."""
    for order in permutations((PREV, SLOT, THROTTLED, NEXT)):
        last = _last(module, LINEAGE, order)
        assert _due(at_ns=NEXT_SLOT_NS + NS_PER_HOUR, last_run_ns=last, new_trades=100) == (
            _answer(SLOT_ALREADY_RUN, NEXT_SLOT_NS)
        ), order
        assert last == NEXT_SLOT_NS, order
    # Without the next slot's study, the THROTTLE at T is the latest run.
    last = _last(module, LINEAGE, iter([THROTTLED, SLOT, PREV]))
    five = SLOT_NS + 5 * WEEK_NS
    assert _due(at_ns=five, last_run_ns=last, new_trades=0) == _answer(NOT_ENOUGH, five)
    assert last == THROTTLE_NS


def an_empty_history_is_a_lineage_never_run(module: ModuleType) -> None:
    """Nothing completed gives ``None``: the schedule's never-run case, due on trades only."""
    empties: tuple[object, ...] = ((), [], iter(()))
    for empty in empties:
        last = _last(module, LINEAGE, empty)
        assert _due(at_ns=SLOT_NS, last_run_ns=last, new_trades=99) == _answer(NOT_ENOUGH, SLOT_NS)
        assert last is None
    never = _last(module, LINEAGE, ())
    assert _due(at_ns=SLOT_NS, last_run_ns=never, new_trades=100) == _answer(TRADES, SLOT_NS)
    # The adjacent history: one completed study gives its run instant.
    assert _last(module, LINEAGE, [PREV]) == PREV_RUN_NS


def a_crashed_study_is_not_a_run(module: ModuleType) -> None:
    """The study of slot S was planned and crashed (no result): no pair can count it, its slot
    stays open and planning again on Monday gives the same study; once completed, it is used."""
    history = [PREV]
    last = _last(module, LINEAGE, history)
    assert _replan(at_ns=SLOT_NS, last_run_ns=last, new_trades=100) == SLOT_PLAN
    # The crashed plan cannot be passed as a run: alone, as a one-item tuple, or with no result.
    pair_refusal = Refused(TypeError, PAIR_REFUSAL_TEXT)
    assert _last(module, LINEAGE, [*history, SLOT_PLAN]) == pair_refusal
    assert _last(module, LINEAGE, [*history, (SLOT_PLAN,)]) == pair_refusal
    assert _last(module, LINEAGE, [*history, (SLOT_PLAN, None)]) == Refused(
        TypeError, "a completed study's result must be a RetuneStudyResult, not NoneType"
    )
    again = _replan(at_ns=MONDAY_NS, last_run_ns=_last(module, LINEAGE, history), new_trades=100)
    assert type(again) is RetuneStudyPlan, again
    assert again.study_id == SLOT_PLAN.study_id
    assert again == SLOT_PLAN
    # The adjacent history: the same study completed uses up its slot.
    done = _last(module, LINEAGE, [*history, SLOT])
    assert _replan(at_ns=MONDAY_NS, last_run_ns=done, new_trades=100) == RetuneNotDue(
        reason=SLOT_ALREADY_RUN, slot_start_ns=SLOT_NS
    )


def the_types_are_exact(module: ModuleType) -> None:
    """Exactly a str lineage id, a tuple of two, exactly the plan class and the result class."""
    assert _last(module, LINEAGE, (SLOT,)) == SLOT_NS
    assert _last(module, 1, (SLOT,)) == Refused(TypeError, "lineage_id must be a str, not int")
    assert _last(module, LooseText(LINEAGE), (SLOT,)) == Refused(
        TypeError, "lineage_id must be a str, not LooseText"
    )
    pair_refusal = Refused(TypeError, PAIR_REFUSAL_TEXT)
    assert _last(module, LINEAGE, [list(SLOT)]) == pair_refusal
    assert _last(module, LINEAGE, [(*SLOT, SLOT[1])]) == pair_refusal
    assert _last(module, LINEAGE, [(SLOT[1], SLOT_PLAN)]) == Refused(
        TypeError, "a completed study's plan must be a RetuneStudyPlan, not RetuneStudyResult"
    )
    assert _last(module, LINEAGE, [(LOOSE_PLAN, SLOT[1])]) == Refused(
        TypeError, "a completed study's plan must be a RetuneStudyPlan, not LoosePlan"
    )
    assert _last(module, LINEAGE, [(SLOT_PLAN, LOOSE_RESULT)]) == Refused(
        TypeError, "a completed study's result must be a RetuneStudyResult, not LooseResult"
    )


def the_lineage_id_is_a_lineage_id(module: ModuleType) -> None:
    """``plan_vocab.is_lineage_id``, checked before any pair is read; a refusal shows 40 chars."""
    error = module.RetuneHistoryError
    assert _last(module, "crp", ()) is None
    assert _last(module, "c" * 40, ()) is None
    assert _last(module, "cr", ()) == Refused(error, "not a lineage id: 'cr'")
    assert _last(module, "Crp1_pump_follow", ()) == Refused(
        error, "not a lineage id: 'Crp1_pump_follow'"
    )
    assert _last(module, "c" * 41, ()) == Refused(error, f"not a lineage id: {'c' * 40!r}")
    assert _last(module, "cr", [(SLOT_PLAN, None)]) == Refused(error, "not a lineage id: 'cr'")


def a_foreign_lineage_is_refused(module: ModuleType) -> None:
    """Another lineage's study is refused, so it never uses up this lineage's slot."""
    refusal = Refused(
        module.RetuneHistoryError,
        f"the study {FOREIGN_PLAN.study_id} is a re-tune of {OTHER_LINEAGE!r}, not of {LINEAGE!r}",
    )
    assert _last(module, LINEAGE, [FOREIGN]) == refusal
    assert _last(module, LINEAGE, [PREV, FOREIGN]) == refusal
    # The adjacent lineage: the same study is that lineage's own run.
    assert _last(module, OTHER_LINEAGE, [FOREIGN]) == SLOT_NS
    own = _last(module, LINEAGE, [PREV])
    assert _due(at_ns=SLOT_NS + NS_PER_HOUR, last_run_ns=own, new_trades=100) == _answer(
        TRADES, SLOT_NS
    )


def a_result_proves_its_own_plan(module: ModuleType) -> None:
    """The result's study id and lineage are its plan's; a refusal shows at most 40 chars."""
    error = module.RetuneHistoryError
    assert _last(module, LINEAGE, [SLOT]) == SLOT_NS
    for other in (NEXT[1], FOREIGN[1], SLOT_RESULT_LONG_ID):
        assert _last(module, LINEAGE, [PREV, (SLOT_PLAN, other)]) == Refused(
            error,
            f"the result of {other.study_id[:40]!r} is not a result of the study "
            f"{SLOT_PLAN.study_id}",
        )
    for forged in (SLOT_RESULT_OTHER_LINEAGE, SLOT_RESULT_LONG_LINEAGE):
        assert _last(module, LINEAGE, [(SLOT_PLAN, forged)]) == Refused(
            error,
            f"the result of the study {SLOT_PLAN.study_id} names the lineage "
            f"{forged.lineage_id[:40]!r}, not its plan's {LINEAGE!r}",
        )


def a_study_completes_once(module: ModuleType) -> None:
    """A study id appears once, whatever its result; two studies with one run instant pass."""
    refusal = Refused(
        module.RetuneHistoryError, f"the study {SLOT_PLAN.study_id} is completed more than once"
    )
    assert _last(module, LINEAGE, [SLOT, SLOT]) == refusal
    assert _last(module, LINEAGE, [SLOT, THROTTLED, (SLOT_PLAN, SLOT_RESULT_AGAIN)]) == refusal
    # The adjacent history: another study of the same slot start is not a repeat.
    assert _last(module, LINEAGE, [SLOT, AT_SLOT]) == SLOT_NS


MODULE_CONTROLS: Final[tuple[ModuleControl, ...]] = (
    a_completed_slot_study_uses_up_its_slot,
    the_next_slot_is_due_on_trades_or_on_quiet_days_from_the_slot,
    a_completed_throttle_uses_up_the_slot_it_falls_in,
    the_latest_run_wins_whatever_the_order,
    an_empty_history_is_a_lineage_never_run,
    a_crashed_study_is_not_a_run,
    the_types_are_exact,
    the_lineage_id_is_a_lineage_id,
    a_foreign_lineage_is_refused,
    a_result_proves_its_own_plan,
    a_study_completes_once,
)

_RUN_LINE: Final = "    return plan.window_end_ns\n"
_MAX_LINE: Final = "        if latest is None or run_ns > latest:\n"
_PAIR_CHECK: Final = "    if type(row) is not tuple or len(row) != _PAIR_ITEMS:\n"
_PLAN_CHECK: Final = "    if type(plan) is not RetuneStudyPlan:\n"
_RESULT_CHECK: Final = "    if type(result) is not RetuneStudyResult:\n"
_PAIR_READ: Final = (
    "        plan, result = _require_pair(row)\n"
    "        study_id = _proven_study_id(lineage, plan, result)\n"
)
# A plan whose result is None read as a run at its window end: the crashed study counted.
_CRASH_AS_RUN: Final = (
    "        if type(row) is tuple and len(row) == _PAIR_ITEMS and row[1] is None:\n"
    "            plan, result = row[0], None\n"
    "            study_id = plan.study_id\n"
    "        else:\n"
    "            plan, result = _require_pair(row)\n"
    "            study_id = _proven_study_id(lineage, plan, result)\n"
)

MODULE_MUTANTS: Final = (
    pytest.param(
        a_completed_slot_study_uses_up_its_slot,
        _RUN_LINE,
        "    return plan.window_end_ns - 1\n",
        id="slot-run_one_ns_before_the_window_end",
    ),
    pytest.param(
        a_completed_slot_study_uses_up_its_slot,
        _RUN_LINE,
        "    return plan.window_start_ns\n",
        id="slot-run_at_the_window_start",
    ),
    pytest.param(
        the_next_slot_is_due_on_trades_or_on_quiet_days_from_the_slot,
        _RUN_LINE,
        "    return plan.window_end_ns + 1\n",
        id="next-run_one_ns_after_the_window_end",
    ),
    pytest.param(
        the_next_slot_is_due_on_trades_or_on_quiet_days_from_the_slot,
        _RUN_LINE,
        "    return plan.window_start_ns\n",
        id="next-quiet_days_from_the_window_start",
    ),
    pytest.param(
        a_completed_throttle_uses_up_the_slot_it_falls_in,
        _RUN_LINE,
        "    return plan.window_end_ns if plan.slot_start_ns is None else plan.slot_start_ns\n",
        id="throttle-run_at_its_slot_start",
    ),
    pytest.param(
        the_latest_run_wins_whatever_the_order,
        _MAX_LINE,
        "        if latest is None or run_ns < latest:\n",
        id="order-earliest_wins",
    ),
    pytest.param(
        the_latest_run_wins_whatever_the_order,
        _MAX_LINE,
        "        if True:\n",
        id="order-last_given_wins",
    ),
    pytest.param(
        an_empty_history_is_a_lineage_never_run,
        "    latest: int | None = None\n",
        "    latest: int | None = 0\n",
        id="empty-epoch_instead_of_none",
    ),
    pytest.param(
        a_crashed_study_is_not_a_run, _PAIR_READ, _CRASH_AS_RUN, id="crash-counted_as_a_run"
    ),
    pytest.param(
        a_crashed_study_is_not_a_run, _RESULT_CHECK, "    if False:\n", id="crash-result_unchecked"
    ),
    pytest.param(
        a_crashed_study_is_not_a_run, _PAIR_CHECK, "    if False:\n", id="crash-pair_unchecked"
    ),
    pytest.param(
        the_types_are_exact,
        "    if type(lineage_id) is not str:\n",
        "    if not isinstance(lineage_id, str):\n",
        id="types-lineage_subclass",
    ),
    pytest.param(
        the_types_are_exact,
        _PAIR_CHECK,
        "    if len(row) != _PAIR_ITEMS:\n",
        id="types-pair_list",
    ),
    pytest.param(
        the_types_are_exact,
        _PAIR_CHECK,
        "    if type(row) is not tuple:\n",
        id="types-pair_length",
    ),
    pytest.param(
        the_types_are_exact,
        _PLAN_CHECK,
        "    if not isinstance(plan, RetuneStudyPlan):\n",
        id="types-plan_subclass",
    ),
    pytest.param(
        the_types_are_exact,
        _RESULT_CHECK,
        "    if not isinstance(result, RetuneStudyResult):\n",
        id="types-result_subclass",
    ),
    pytest.param(
        the_lineage_id_is_a_lineage_id,
        "    if not is_lineage_id(lineage_id):\n",
        "    if not lineage_id:\n",
        id="lineage-grammar_unchecked",
    ),
    pytest.param(
        the_lineage_id_is_a_lineage_id,
        "{lineage_id[:ID_TEXT_MAX]!r}",
        "{lineage_id!r}",
        id="lineage-refusal_uncut",
    ),
    pytest.param(
        a_foreign_lineage_is_refused,
        "    if plan.lineage_id != lineage_id:\n",
        "    if False:\n",
        id="foreign-unchecked",
    ),
    pytest.param(
        a_result_proves_its_own_plan,
        "    if result.study_id != study_id:\n",
        "    if False:\n",
        id="proof-study_id_unchecked",
    ),
    pytest.param(
        a_result_proves_its_own_plan,
        "    if result.lineage_id != plan.lineage_id:\n",
        "    if False:\n",
        id="proof-lineage_unchecked",
    ),
    pytest.param(
        a_result_proves_its_own_plan,
        "{result.study_id[:ID_TEXT_MAX]!r}",
        "{result.study_id!r}",
        id="proof-study_id_uncut",
    ),
    pytest.param(
        a_result_proves_its_own_plan,
        "{result.lineage_id[:ID_TEXT_MAX]!r}",
        "{result.lineage_id!r}",
        id="proof-lineage_uncut",
    ),
    pytest.param(
        a_study_completes_once,
        "        if study_id in seen:\n",
        "        if False:\n",
        id="repeat-unchecked",
    ),
    pytest.param(
        a_study_completes_once,
        "        seen.add(study_id)\n",
        "        seen.add(lineage)\n",
        id="repeat-not_recorded",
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
    """The slice rule: the plan and study records, ``is_lineage_id`` and two typing names."""
    assert _imports(text) == EXPECTED_IMPORTS


def exact_and_pure(text: str) -> None:
    """No float literal, no true division, no clock, no randomness, no file or OS access."""
    for node in ast.walk(ast.parse(text)):
        assert not (isinstance(node, ast.Constant) and type(node.value) is float), node.lineno
        assert not isinstance(node, ast.Div)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            assert node.func.id not in {"open", "eval", "exec", "compile", "__import__"}
    assert IMPURE_MODULES.isdisjoint(_imports(text))


def docstring_records_the_decisions(text: str) -> None:
    """The run instant, the crashed study, the largest instant, the blocked fact, DATA only."""
    doc = ast.get_docstring(ast.parse(text))
    assert doc is not None
    flat = " ".join(doc.split())
    assert (
        "The run instant of a completed study is its plan's window end (``window_end_ns``): the "
        "slot start for TRADES and QUIET_DAYS, and the instant of the THROTTLE for THROTTLE."
    ) in flat
    assert "the schedule's judgement at the slot start (commit 9f1bbf8e2)" in flat
    assert "A plan without a result, such as a crashed study, is not a run." in flat
    assert "planning again with the same facts gives an equal plan with the same study id" in flat
    assert "The answer is the largest run instant among them" in flat
    assert "stays BLOCKED until they exist" in flat
    assert "DATA only" in flat


TEXT_CONTROLS: Final[tuple[TextControl, ...]] = (
    imports_only_its_suppliers,
    exact_and_pure,
    docstring_records_the_decisions,
)

_TYPING_IMPORT: Final = "from typing import Final\n"
_VOCAB_IMPORT: Final = "from trader_domain.plan_vocab import is_lineage_id\n"

TEXT_MUTANTS: Final = (
    pytest.param(
        imports_only_its_suppliers,
        _TYPING_IMPORT,
        _TYPING_IMPORT + "from trader_domain.clock import NS_PER_S\n",
        id="imports-clock",
    ),
    pytest.param(
        imports_only_its_suppliers,
        _VOCAB_IMPORT,
        "from trader_domain.plan_vocab import is_lineage_id, is_state_token\n",
        id="imports-more_than_is_lineage_id",
    ),
    pytest.param(
        exact_and_pure,
        "_PAIR_ITEMS: Final = 2\n",
        "_PAIR_ITEMS: Final = 2.0\n",
        id="pure-float_constant",
    ),
    pytest.param(
        exact_and_pure,
        _MAX_LINE,
        "        if latest is None or run_ns / 1 > latest:\n",
        id="pure-true_division",
    ),
    pytest.param(
        exact_and_pure,
        _TYPING_IMPORT,
        _TYPING_IMPORT + "import random\n",
        id="pure-randomness",
    ),
    pytest.param(
        docstring_records_the_decisions,
        "start for TRADES and QUIET_DAYS, and the instant",
        "start for TRADES, and the instant",
        id="doc-run_instant",
    ),
    pytest.param(
        docstring_records_the_decisions,
        "commit 9f1bbf8e2",
        "commit 0000000",
        id="doc-schedule_commit",
    ),
    pytest.param(
        docstring_records_the_decisions,
        "such as a crashed study, is not a run.",
        "such as a crashed study, is a run.",
        id="doc-crash",
    ),
    pytest.param(
        docstring_records_the_decisions,
        "gives an equal plan",
        "gives a new plan",
        id="doc-same_study_id",
    ),
    pytest.param(
        docstring_records_the_decisions,
        "largest run instant",
        "earliest run instant",
        id="doc-largest",
    ),
    pytest.param(
        docstring_records_the_decisions,
        "stays BLOCKED until they exist",
        "is derived here",
        id="doc-new_trades_blocked",
    ),
    pytest.param(
        docstring_records_the_decisions,
        "DATA only",
        "a permission",
        id="doc-data_only",
    ),
)


# --- the tests ----------------------------------------------------------------------------------


def _control_id(control: object) -> str:
    return str(getattr(control, "__name__", control))


def test_the_fixture_is_what_the_controls_assume() -> None:
    assert utc_datetime_from_ns(SLOT_NS) == datetime(2026, 1, 4, 1, tzinfo=UTC)
    assert utc_datetime_from_ns(SLOT_NS).weekday() == SUNDAY
    assert utc_datetime_from_ns(PREV_SLOT_NS) == datetime(2025, 12, 28, 1, tzinfo=UTC)
    assert utc_datetime_from_ns(NEXT_SLOT_NS) == datetime(2026, 1, 11, 1, tzinfo=UTC)
    assert utc_datetime_from_ns(PREV_RUN_NS) == datetime(2025, 12, 30, 9, tzinfo=UTC)
    assert utc_datetime_from_ns(MONDAY_NS) == datetime(2026, 1, 5, 1, tzinfo=UTC)
    assert utc_datetime_from_ns(THROTTLE_NS) == datetime(2026, 1, 10, 12, tzinfo=UTC)
    assert utc_datetime_from_ns(THROTTLE_NS).weekday() == SATURDAY
    assert (SCHEDULE.quiet_days, SCHEDULE.min_new_trades, QUIET28.quiet_days) == (30, 100, 28)
    # The quiet-day arithmetic of the controls, from S and from T.
    assert 4 * WEEK_NS < 30 * NS_PER_DAY <= 5 * WEEK_NS
    assert SLOT_NS + 5 * WEEK_NS - THROTTLE_NS < 30 * NS_PER_DAY
    assert SLOT_NS + 6 * WEEK_NS - THROTTLE_NS >= 30 * NS_PER_DAY
    expected = (
        (PREV_PLAN, THROTTLE, PREV_SLOT_NS, PREV_RUN_NS),
        (SLOT_PLAN, TRADES, SLOT_NS, SLOT_NS),
        (AT_SLOT_PLAN, THROTTLE, SLOT_NS, SLOT_NS),
        (THROTTLE_PLAN, THROTTLE, SLOT_NS, THROTTLE_NS),
        (NEXT_PLAN, TRADES, NEXT_SLOT_NS, NEXT_SLOT_NS),
        (FOREIGN_PLAN, TRADES, SLOT_NS, SLOT_NS),
    )
    for plan, reason, slot, end in expected:
        assert (plan.reason, plan.slot_start_ns, plan.window_end_ns) == (reason, slot, end)
        assert plan.candidate_ids == GRID_IDS
        assert len(plan.study_id) <= ID_TEXT_MAX
    assert len({row[0].study_id for row in expected}) == len(expected)
    assert len(GRID_IDS) == 3
    assert FOREIGN_PLAN.lineage_id == OTHER_LINEAGE
    for plan, result in (PREV, SLOT, AT_SLOT, THROTTLED, NEXT, FOREIGN):
        assert type(result) is RetuneStudyResult
        assert (result.study_id, result.lineage_id) == (plan.study_id, plan.lineage_id)
    # The slot's study planned late on Monday is the same study (lab_retune_plan decision 1).
    late = _plan(at_ns=MONDAY_NS, last_run_ns=PREV_RUN_NS, new_trades=100, throttle=False)
    assert late == SLOT_PLAN
    assert SLOT_RESULT_AGAIN.study_id == SLOT_PLAN.study_id
    assert SLOT_RESULT_AGAIN.result_id != SLOT[1].result_id
    assert (SLOT_RESULT_OTHER_LINEAGE.study_id, SLOT_RESULT_OTHER_LINEAGE.lineage_id) == (
        SLOT_PLAN.study_id,
        OTHER_LINEAGE,
    )
    assert ID_TEXT_MAX == 40
    assert len(SLOT_RESULT_LONG_LINEAGE.lineage_id) > ID_TEXT_MAX
    assert len(SLOT_RESULT_LONG_ID.study_id) > ID_TEXT_MAX
    assert (type(LOOSE_PLAN), LOOSE_PLAN.study_id) == (LoosePlan, SLOT_PLAN.study_id)
    assert (type(LOOSE_RESULT), LOOSE_RESULT.study_id) == (LooseResult, SLOT_PLAN.study_id)
    assert issubclass(lab_retune_history.RetuneHistoryError, ValueError)


@pytest.mark.parametrize("control", MODULE_CONTROLS, ids=_control_id)
def test_the_control_holds_on_the_real_module(control: ModuleControl) -> None:
    control(lab_retune_history)


@pytest.mark.parametrize("control", TEXT_CONTROLS, ids=_control_id)
def test_the_text_control_holds_on_the_real_source(control: TextControl) -> None:
    control(_source())


@pytest.mark.parametrize(("control", "anchor", "replacement"), MODULE_MUTANTS)
def test_the_control_kills_its_mutant(
    monkeypatch: pytest.MonkeyPatch, control: ModuleControl, anchor: str, replacement: str
) -> None:
    control(lab_retune_history)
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


_LAST_LINE: Final = "    return latest\n"


def test_an_unchanged_copy_passes_every_control(monkeypatch: pytest.MonkeyPatch) -> None:
    # The executed copy behaves as the real module, so a kill above is the replacement's doing.
    copy = _mutant(monkeypatch, _LAST_LINE, _LAST_LINE)
    assert copy is not lab_retune_history
    assert copy.RetuneHistoryError is not lab_retune_history.RetuneHistoryError
    for control in MODULE_CONTROLS:
        control(copy)


def test_a_missing_or_repeated_anchor_is_never_a_kill(monkeypatch: pytest.MonkeyPatch) -> None:
    assert SOURCE.name == "lab_retune_history.py"
    assert SOURCE.is_file()
    with pytest.raises(MutantNotAppliedError):
        _mutant(monkeypatch, "no such text in the module", "x")
    with pytest.raises(MutantNotAppliedError):
        _mutant(monkeypatch, "RetuneHistoryError", "x")
