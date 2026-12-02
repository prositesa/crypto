"""The last re-tune instant of one lineage, from its own completed studies (L0).

Owner document: .cache/learning-design/PLAN.md, task LE12 "Lab bridge", line "Schedule"
    (PLAN.md:1385: "a weekly bounded re-tune per lineage (Sunday 01:00 UTC) when at least 100 new
    trades or 30 days have passed, or at once on a THROTTLE"); .cache/ROADMAP.md:450 (LE-12); the
    ``last_run_ns`` fact of ``lab_retune_schedule.retune_due`` and
    ``lab_retune_plan.plan_retune_study``.
Filled in: Phase 15 (LE12), the re-tune history slice.

"When did this lineage last re-tune?" ``retune_due`` and ``plan_retune_study`` take the answer as
``last_run_ns``. ``last_retune_ns(lineage_id, completed)`` derives it from the lineage's own
completed re-tunes and from nothing else: ``completed`` holds one (``RetuneStudyPlan``,
``RetuneStudyResult``) pair per completed study, in any order, and is read once. The answer is the
largest run instant among them, or ``None`` when nothing has completed (the never-run case of the
schedule's decision 1).

The lineage id is checked first, before any pair is read. Then each pair, in the order given:

1. exact types: each pair is a ``tuple`` of two, its plan exactly a ``RetuneStudyPlan`` and its
   result exactly a ``RetuneStudyResult`` (a subclass, a lone plan or a ``None`` result is a
   ``TypeError``);
2. the plan is a re-tune of ``lineage_id``: another lineage's study never uses up this lineage's
   slot;
3. the result proves its own plan: its ``study_id`` is the plan's ``study_id`` and its
   ``lineage_id`` is the plan's ``lineage_id``;
4. each study id appears at most once: a study completes once, and two results of one plan are a
   repeat.

``lineage_id`` must be exactly a ``str`` (``TypeError``) and a lineage id
(``plan_vocab.is_lineage_id``). Every refusal of a value is a ``RetuneHistoryError`` (a
``ValueError``); a wrong type is a ``TypeError``.

What its answer is: a fact about past studies, DATA only. It does not say that a re-tune is due
(``retune_due`` decides that) and it grants nothing.

Decisions the plan leaves open, taken here:

1. The run instant of a completed study is its plan's window end (``window_end_ns``): the slot
   start for TRADES and QUIET_DAYS, and the instant of the THROTTLE for THROTTLE. It is neither
   the instant the study was planned nor the instant it finished. This is ``lab_retune_plan``
   decision 1 read backwards, and it agrees with the schedule's judgement at the slot start
   (commit 9f1bbf8e2): a TRADES or QUIET_DAYS study planned late (on Monday, for Sunday's slot)
   saw the data up to the slot start, so it uses up that slot, and the next slot's quiet days and
   new trades are counted from that slot start, the end of the data the study saw. A THROTTLE
   study at T uses up the slot that started at or before T and leaves the next slot open.
2. A plan without a result, such as a crashed study, is not a run. Only completed pairs are
   passed; a pair whose result is missing is refused (``TypeError``), never read as a run. So the
   crashed study's slot stays open, and planning again with the same facts gives an equal plan
   with the same study id (``lab_retune_plan`` decision 1).
3. The ``new_trades`` fact (the trades closed after the last run, counted at the slot start) is
   not derived here: it needs the LE4 trade records and stays BLOCKED until they exist.

No I/O, no clock read, no float, no randomness.
"""

from collections.abc import Iterable
from typing import Final

from trader_domain.lab_retune_plan import ID_TEXT_MAX, RetuneStudyPlan
from trader_domain.lab_retune_study import RetuneStudyResult
from trader_domain.plan_vocab import is_lineage_id

type CompletedStudy = tuple[RetuneStudyPlan, RetuneStudyResult]

_PAIR_ITEMS: Final = 2


class RetuneHistoryError(ValueError):
    """A completed-study history, or a value of one, that this module refuses."""


def _require_lineage(lineage_id: object) -> str:
    if type(lineage_id) is not str:
        raise TypeError(f"lineage_id must be a str, not {type(lineage_id).__name__}")
    if not is_lineage_id(lineage_id):
        raise RetuneHistoryError(f"not a lineage id: {lineage_id[:ID_TEXT_MAX]!r}")
    return lineage_id


def _require_pair(row: object) -> CompletedStudy:
    """The plan and the result of one completed study, when each is exactly its class."""
    if type(row) is not tuple or len(row) != _PAIR_ITEMS:
        raise TypeError("a completed study must be a (RetuneStudyPlan, RetuneStudyResult) pair")
    plan: object
    result: object
    plan, result = row
    if type(plan) is not RetuneStudyPlan:
        raise TypeError(
            f"a completed study's plan must be a RetuneStudyPlan, not {type(plan).__name__}"
        )
    if type(result) is not RetuneStudyResult:
        raise TypeError(
            f"a completed study's result must be a RetuneStudyResult, not {type(result).__name__}"
        )
    return plan, result


def _proven_study_id(lineage_id: str, plan: RetuneStudyPlan, result: RetuneStudyResult) -> str:
    """The plan's study id, when the plan is a re-tune of ``lineage_id`` and the result is its
    own result."""
    study_id = plan.study_id
    if plan.lineage_id != lineage_id:
        raise RetuneHistoryError(
            f"the study {study_id} is a re-tune of {plan.lineage_id!r}, not of {lineage_id!r}"
        )
    if result.study_id != study_id:
        raise RetuneHistoryError(
            f"the result of {result.study_id[:ID_TEXT_MAX]!r} is not a result of the study "
            f"{study_id}"
        )
    if result.lineage_id != plan.lineage_id:
        raise RetuneHistoryError(
            f"the result of the study {study_id} names the lineage "
            f"{result.lineage_id[:ID_TEXT_MAX]!r}, not its plan's {plan.lineage_id!r}"
        )
    return study_id


def _run_instant_ns(plan: RetuneStudyPlan) -> int:
    """Open decision 1: the run instant of a completed study is its plan's window end."""
    return plan.window_end_ns


def last_retune_ns(lineage_id: str, completed: Iterable[CompletedStudy]) -> int | None:
    """The instant of the last completed re-tune of ``lineage_id``, or ``None`` when none has
    completed. See the module docstring for the checks and the run instant.

    Raises:
        TypeError: ``lineage_id`` is not exactly a ``str``, or an item of ``completed`` is not a
            ``tuple`` of exactly a ``RetuneStudyPlan`` and exactly a ``RetuneStudyResult``.
        RetuneHistoryError: ``lineage_id`` is not a lineage id, a plan is a re-tune of another
            lineage, a result names another study or another lineage than its plan, or a study
            is completed more than once.
    """
    lineage = _require_lineage(lineage_id)
    latest: int | None = None
    seen: set[str] = set()
    for row in completed:
        plan, result = _require_pair(row)
        study_id = _proven_study_id(lineage, plan, result)
        if study_id in seen:
            raise RetuneHistoryError(f"the study {study_id} is completed more than once")
        seen.add(study_id)
        run_ns = _run_instant_ns(plan)
        if latest is None or run_ns > latest:
            latest = run_ns
    return latest
