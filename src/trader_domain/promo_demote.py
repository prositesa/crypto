"""Demotion of a MAJOR version: the two deterministic tables, the landing rung, retirement and the
cooldown (L0).

"Given these facts about one version at exchange time ``now_ns``, which demotion fires, how strict
is it, which rung does the version land on, is the version due for retirement, and may it be
judged for promotion again?" Each answer is a pure function of its inputs: no AI episode, no
persistence window, no clock (LR-27).

* ``demotion_decision`` is the table of the learning plan 5.9 ("Demotion: deterministic,
  immediate, no AI"): the size action. Each fired trigger maps to one fixed action and the
  strictest action wins, so a decision is never less strict than any trigger that fired:

  ====================== ============================================================ ========
  trigger                fires when                                                   action
  ====================== ============================================================ ========
  CUSUM_OFF              the CUSUM detector is at its OFF level                       OFF
  RB4                    the RB4 level holds                                          OFF
  PROTECTION_FAILURE     a protection failure happened                                OFF
  EXECUTION_INCIDENT     at least ``exec_incidents_max`` incidents lie at most
                         ``exec_incidents_window_days`` back                          THROTTLE
  ROLE_QUORUM_LOST       brain plan families only: the role quorum has been lost for
                         at least ``role_quorum_max_hours``                           THROTTLE
  DATA_QUALITY_FAILURE   data quality has been failing for at least ``dq_max_hours``  THROTTLE
  ====================== ============================================================ ========

  Boundaries are exact and all on the strict side: an incident exactly 30 days old still counts
  (one nanosecond older does not), and the count fires at exactly ``exec_incidents_max`` (one
  fewer does not; the proposed 1 makes one incident fire); a quorum lost for exactly 72 h and a
  data-quality failure of exactly 12 h fire (one nanosecond less does not).
* ``stage_demotion`` is the table of ``docs/LEARNING_RESEARCH.md`` 8.5 (LR-27): the rung action.
  Each fired trigger takes the action of its key ``promo.demote.<trigger>.action``, a
  ``trader_domain.promo_stage.RungAction`` (ONE_RUNG or PAPER):

  - DRAWDOWN_SOFT: the drawdown of the stage book is at least ``drawdown_soft_fraction``; the
    action is ``drawdown_action``.
  - DRAWDOWN_HARD: the drawdown is at least ``drawdown_hard_fraction``; the action is PAPER
    (reading 2).
  - EXPECTANCY: the expectancy CUSUM is at its alarm. An input fact: LE1 owns the CUSUM, run
    against the lower bound accepted at the last gate with ``promo.demote.expectancy.arl0_trades``.
  - EXEC_INCIDENTS: at least ``exec_incidents_max`` incidents lie at most
    ``exec_incidents_window_days`` back.
  - PROTECTION_FAILURES: at least ``protection_failures_max`` protection failures (INV-01
    emergency closes) are counted. LR 8.5 gives this trigger no window; the period the desk
    counts over is reading 5.
  - AAL: the AAL has been below AI_FULL for at least ``aal_max_hours``. Every version: LR 8.5
    gives this row no scope (reading 3).
  - DQ: data quality has been failing for at least ``dq_max_hours``.
  - SLIP_ERROR: the slippage-model error against real fills is at least ``slip_error``. The fact
    ``real_fills_exist`` says whether real fills exist to compare (PAPER and SHADOW fills are
    modelled, LR 8.4). With real fills the error is required: ``None`` is refused, so a missing
    measurement is never read as "no fills". Without real fills an error is refused, and the
    only value is ``None``, which never fires.

  The strictest action wins: PAPER is stricter than ONE_RUNG. ``action`` is that register
  strictness (the LR-32 register reads the change from PAPER to one rung as the LOOSEN), not the
  rung the version lands on. Every fired trigger is listed with its own action in
  ``StageTrigger`` order; ``action`` is ``None`` when nothing fired. The boundaries are those of
  the first table: a threshold reached exactly fires, one step short does not, and a start after
  ``now_ns`` fires.
* ``stage_landing(current, result)`` is the rung the version lands on, and the desk lands the
  version with it, not with ``promo_stage.demotion_target(current, result.action)``.
  ``demotion_target`` leaves PAPER UNCHANGED at PAPER and OBSERVE while ONE_RUNG moves those
  rungs one down, so the strictest action alone lands higher (looser) than ONE_RUNG when both
  fire there. ``stage_landing`` applies ``demotion_target`` to each distinct fired action and
  takes the decided stage with the lowest rung: MOVED when it lies below ``current``, UNCHANGED
  at ``current`` when it does not (reading 4). RETIRED is RETIRED_TERMINAL; with no fired trigger
  the version is UNCHANGED at ``current``.
* ``refused_landing(current)`` is the rung the version lands on when the LR 8.5 answer itself is
  refused: the lowest landing of both actions, never above the landing of a healthy single
  trigger and never upward (reading 6).

Readings recorded here (not stated word for word by the owner documents):

1. Two tables, two outputs. Plan 5.9 gives the size action (NONE, THROTTLE, OFF) and LR 8.5 the
   rung action (ONE_RUNG, PAPER). They are separate outputs: neither is derived from the other,
   the desk applies both, and each only lowers risk (INV-05). Several triggers watch the same
   event in both tables (a protection failure, an execution incident, data quality); RB4 has only
   a size action, drawdown and slippage error only a rung action, plan 5.9's CUSUM OFF level and
   LR 8.5's expectancy alarm stay separate LE1 inputs, and the role quorum and the AAL are
   different conditions (reading 3).
2. The drawdown column says "one rung; PAPER" with the single key ``promo.demote.drawdown.action``.
   The soft threshold takes the policy action and the hard threshold takes PAPER, the strict side
   of the column (INV-05). A hard fraction below the soft fraction is refused.
3. One hour key, two conditions. Plan 5.9's "role quorum lost for 72 h" and LR 8.5's
   ``aal.max_hours`` below AI_FULL (proposed 72) are different conditions. The role quorum is the
   deciding roles being filled: FINAL, RISK and one BULL or BEAR (readme-answers 2026-10-15,
   decision-quality C22). The AAL is below AI_FULL when fewer than two provider families are
   READY (GLOSSARY D-13 and 2.4); under AI_SINGLE the roles can still be filled. Only the hour
   value is shared, by reading: ``promo.demote.aal.max_hours`` binds both
   ``DemotionPolicy.role_quorum_max_hours`` and ``StageDemotionPolicy.aal_max_hours``. Each fact
   has its own source and the desk never feeds one into both: ``role_quorum_lost_since_ns`` is
   the start of the current loss of the role quorum (the deciding roles of the brain plan), and
   ``aal_below_full_since_ns`` is the start of the current AAL level below AI_FULL (the provider
   states the AAL aggregates). Each table keeps the scope of its own owner text: plan 5.9 says
   "for brain plan families", so ``ROLE_QUORUM_LOST`` fires for brain plan families only; LR 8.5
   gives its AAL row no scope, so the AAL row applies to every version and
   ``StageDemotionFacts`` carries no family fact. The AAL is one level for the whole system
   (GLOSSARY 2.4): it gates every entry (ARCHITECTURE AR-M-03), and AI_SINGLE marks diversity LOW
   on every decision (AI_PROVIDERS 12), so its loss is no brain-only condition. A brain-only AAL
   row would demote less, the loose side (INV-05, plan section 8): only an owner decision recorded
   in readme-answers could narrow it.
4. The landing (rereview p16 r3). LR 8.5 gives one action per trigger, not the rung a version
   lands on when several actions fire at once. ``stage_landing`` takes the lowest rung that any
   single fired action decides, so one more fired trigger never lands a version higher than the
   triggers without it. An UNDECIDED_FIRST_LIVE (ONE_RUNG from FULL_LIVE, RD-Q-49) is read as a
   rung at or above PAPER: the candidates of RD-Q-49 run from CONTROLLED_LIVE down to SHADOW or
   PAPER (LR 8 intro, item 4). So a decided PAPER, or any decided rung below it, is never hidden
   by an UNDECIDED_FIRST_LIVE, and a decided rung above PAPER never hides one: the landing is
   then UNDECIDED_FIRST_LIVE.
5. The PROTECTION_FAILURES counting period, a reading for the owner. LR 8.5 gives the row no
   window. The desk counts the protection failures on rows recorded after the later of the
   version's last demotion and its entry into its current stage (LR-27, "rows recorded after the
   demotion"). A lifetime count would fire the row again at once on every re-promoted version
   that ever had one emergency close and demote it in a loop until it is retired; a narrower
   count would miss failures. Only an owner decision changes this period.
6. A refusal is never an answer: the desk catches ``DemoteError`` and fails closed with the action
   each function's docstring names, and a fail-closed landing never lies above the landing of a
   healthy single trigger (reading 4, INV-05). A demotion never waits (LR-27, LR-47).

   - A refused ``demotion_decision`` is OFF, the strictest action of plan 5.9.
   - A refused ``stage_demotion`` records PAPER, the strictest action of LR 8.5, as the register
     action, but PAPER is not the landing: ``demotion_target(current, PAPER)`` leaves LAB,
     OBSERVE and PAPER UNCHANGED while one ONE_RUNG trigger moves OBSERVE to LAB and PAPER to
     OBSERVE, so a refusal landed with PAPER would stay higher than a healthy trigger (review
     p16 r4). The version lands with ``refused_landing(current)``, the lowest landing of both
     actions: ``stage_landing(current, r)`` for a result ``r`` with one ONE_RUNG row and one
     PAPER row fired. LAB stays at LAB, OBSERVE lands on LAB, PAPER on OBSERVE, and SHADOW,
     CONTROLLED_LIVE and FULL_LIVE on PAPER; RETIRED stays terminal; nothing moves up.
   - A ``stage_landing`` refused for its ``result`` lands the same way, with
     ``refused_landing(current)``. A ``stage_landing`` or ``refused_landing`` refused for
     ``current`` (outside the closed ``Stage`` set) has no rung to land on: the desk holds every
     upward move, stops new entries of the version (OFF, the strictest action of plan 5.9) and
     alerts.
   - A refused ``demotion_policies_from_values`` leaves both tables without a policy, so both
     refuse: OFF for the size, PAPER in the register and ``refused_landing(current)`` for the
     rung.
   - A refused ``retire_due`` means no upward move and no re-promotion while demotions still
     apply; the version is never retired and its demotion count never cleared on a refusal, and
     the desk alerts.
   - A refused ``repromotion_allowed`` is no re-promotion; a refused ``evidence_rows_after``
     gives no evidence row.

Clock asymmetry. A time after ``now_ns`` (two clocks disagree) is counted as fired by
``demotion_decision`` and ``stage_demotion``: the uncertain reading takes the stricter side. The
same time is refused with ``TIME_IN_FUTURE`` by ``retire_due`` and ``repromotion_allowed``, and
the desk then takes their fail-closed actions of reading 6.

* ``retire_due``: retirement after ``max_demotions`` demotions inside ``window_days``
  (``promo.retire.*``). A demotion exactly ``window_days`` old still counts. Times that are
  unsorted, repeated or after ``now_ns`` are refused, never repaired.
* ``repromotion_allowed`` and ``evidence_rows_after``: a demoted version is judged again only
  after ``promo.cooldown_s.after_demotion`` and only on rows recorded strictly after the demotion
  (LR-27, LE13).

Missing policy values fail closed (plan section 8). Every field of ``DemotionPolicy`` and
``StageDemotionPolicy`` defaults to ``None``, the missing key. A record with a missing value, or a
value of another type or outside its domain, refuses at construction with
``SYS.POLICY_INCOMPLETE`` naming the first such field (so ``DemotionPolicy()`` refuses), and each
table reads its whole policy again before any fact. ``retire_due`` and ``repromotion_allowed``
take their keys without a default. ``TEMPLATE_PLAN59_DEMOTION``, ``TEMPLATE_LR85_STAGE`` and
``TEMPLATE_RETIRE_*`` are the proposed defaults the owner adopts or changes, never fallbacks.
``DEMOTION_POLICY_KEYS`` and ``STAGE_POLICY_KEYS`` name the ``promo.*`` key of every field. Every
time is an integer count of nanoseconds; fractions are ``Decimal``; there is no float here.

``demotion_policies_from_values(values)`` builds both records from one ``promo.*`` mapping and
reads each key exactly once, so the four keys both tables use (``exec_incidents.max``,
``exec_incidents.window_days``, ``aal.max_hours``, ``dq.max_hours``) always land equal in both.
Counts, hours and days are integral ``Decimal`` values of at least 0 (the COUNT domain in which
``promo_criteria`` reads counts), bounded before ``int()``: a count, or an hour or day value in
nanoseconds, above ``2**63 - 1`` is refused. Fractions and ``slip_error`` are finite ``Decimal``
values and actions are ``RungAction`` text. A missing key, a value of another type or a value
outside the record's domain refuses with ``SYS.POLICY_INCOMPLETE`` naming the ``promo.*`` key: the
keys are checked one by one in ``STAGE_POLICY_KEYS`` order, then the hard drawdown fraction
against the soft one (reading 2).

Owner document: the learning plan of ``.cache/learning-design/PLAN.md`` section 5.9 (Demotion)
    and task LE13; ``docs/LEARNING_RESEARCH.md`` 8.5 (LR-27, the ``promo.demote.*``,
    ``promo.retire.*`` and ``promo.cooldown_s.after_demotion`` keys).
Filled in: Phase 16 (LE13d kernel, 2026-11-12; the LR 8.5 stage table, 2026-11-12; its AAL row
    on every version, 2026-11-12; the landing, the one mapping reader and the real-fills fact,
    2026-11-12; the fail-closed landing of a refusal, 2026-11-12). The keys are plain parameters
    here; the desk that reads ``promo.*`` through the injected settings binds them (LE13).

Pure L0: no I/O, no clock, no randomness; the one project import is the sibling
``trader_domain.promo_stage`` (the rung actions, the stages and ``demotion_target``).
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from types import MappingProxyType
from typing import Final

from trader_domain.promo_stage import (
    DemotionOutcome,
    DemotionTarget,
    RungAction,
    Stage,
    demotion_target,
    rung_index,
)

NS_PER_SECOND: Final = 1_000_000_000
NS_PER_HOUR: Final = 3_600 * NS_PER_SECOND
NS_PER_DAY: Final = 24 * NS_PER_HOUR

TEMPLATE_RETIRE_MAX_DEMOTIONS: Final = 3
TEMPLATE_RETIRE_WINDOW_DAYS: Final = 90
"""Plan 5.9 and ``promo.retire.max_demotions`` / ``.window_days``: proposed, never a fallback."""

_ZERO: Final = Decimal(0)
_ONE: Final = Decimal(1)
_INT64_MAX: Final = 2**63 - 1
"""The largest count, or hour or day value in nanoseconds, a ``promo.*`` mapping may carry."""
_PAIR: Final = 2
_UNDECIDED_FLOOR: Final = Stage.PAPER
"""Reading 4: an UNDECIDED_FIRST_LIVE landing lies at or above this rung."""
_EVERY_RUNG_ACTION: Final = tuple(RungAction)
"""Reading 6: a refused LR 8.5 answer lands as if every action of the table had fired."""


class DemotionTrigger(StrEnum):
    """The closed set of plan 5.9, in the fixed order in which a decision lists what fired."""

    CUSUM_OFF = "CUSUM_OFF"
    RB4 = "RB4"
    PROTECTION_FAILURE = "PROTECTION_FAILURE"
    EXECUTION_INCIDENT = "EXECUTION_INCIDENT"
    ROLE_QUORUM_LOST = "ROLE_QUORUM_LOST"
    DATA_QUALITY_FAILURE = "DATA_QUALITY_FAILURE"


class DemotionAction(StrEnum):
    """What a demotion does, from the mildest to the strictest: NONE < THROTTLE < OFF.

    ``<``, ``<=``, ``>``, ``>=`` (and so ``max``, ``min``, ``sorted``) follow that strictness
    order, not the alphabetical order of the text values (where "OFF" < "THROTTLE"). Ordering an
    action against anything that is not a ``DemotionAction`` is a ``TypeError``: a bare text has
    no strictness. Equality and hashing stay those of the text value.
    """

    NONE = "NONE"
    THROTTLE = "THROTTLE"
    OFF = "OFF"

    def _rank_pair(self, other: object) -> tuple[int, int]:
        if type(other) is not DemotionAction:
            raise TypeError("a DemotionAction is ordered only against a DemotionAction")
        return _ACTION_RANK[self], _ACTION_RANK[other]

    def __lt__(self, other: str) -> bool:
        mine, theirs = self._rank_pair(other)
        return mine < theirs

    def __le__(self, other: str) -> bool:
        mine, theirs = self._rank_pair(other)
        return mine <= theirs

    def __gt__(self, other: str) -> bool:
        mine, theirs = self._rank_pair(other)
        return mine > theirs

    def __ge__(self, other: str) -> bool:
        mine, theirs = self._rank_pair(other)
        return mine >= theirs


_ACTION_RANK: Final = MappingProxyType(
    {DemotionAction.NONE: 0, DemotionAction.THROTTLE: 1, DemotionAction.OFF: 2}
)

TRIGGER_ACTION: Final = MappingProxyType(
    {
        DemotionTrigger.CUSUM_OFF: DemotionAction.OFF,
        DemotionTrigger.RB4: DemotionAction.OFF,
        DemotionTrigger.PROTECTION_FAILURE: DemotionAction.OFF,
        DemotionTrigger.EXECUTION_INCIDENT: DemotionAction.THROTTLE,
        DemotionTrigger.ROLE_QUORUM_LOST: DemotionAction.THROTTLE,
        DemotionTrigger.DATA_QUALITY_FAILURE: DemotionAction.THROTTLE,
    }
)
"""Plan 5.9: the one action of each trigger."""


class StageTrigger(StrEnum):
    """The closed set of LR 8.5, in the fixed order in which a result lists what fired."""

    DRAWDOWN_SOFT = "DRAWDOWN_SOFT"
    DRAWDOWN_HARD = "DRAWDOWN_HARD"
    EXPECTANCY = "EXPECTANCY"
    EXEC_INCIDENTS = "EXEC_INCIDENTS"
    PROTECTION_FAILURES = "PROTECTION_FAILURES"
    AAL = "AAL"
    DQ = "DQ"
    SLIP_ERROR = "SLIP_ERROR"


STAGE_TRIGGER_NAME: Final = MappingProxyType(
    {
        StageTrigger.DRAWDOWN_SOFT: "drawdown",
        StageTrigger.DRAWDOWN_HARD: "drawdown",
        StageTrigger.EXPECTANCY: "expectancy",
        StageTrigger.EXEC_INCIDENTS: "exec_incidents",
        StageTrigger.PROTECTION_FAILURES: "protection_failures",
        StageTrigger.AAL: "aal",
        StageTrigger.DQ: "dq",
        StageTrigger.SLIP_ERROR: "slip_error",
    }
)
"""The LR 8.5 trigger of each row: the ``<trigger>`` of ``promo.demote.<trigger>.*``."""

_RUNG_RANK: Final = MappingProxyType({RungAction.ONE_RUNG: 1, RungAction.PAPER: 2})

DEMOTION_POLICY_KEYS: Final = MappingProxyType(
    {
        "exec_incidents_window_days": "promo.demote.exec_incidents.window_days",
        "exec_incidents_max": "promo.demote.exec_incidents.max",
        "role_quorum_max_hours": "promo.demote.aal.max_hours",  # reading 3: the hour key only
        "dq_max_hours": "promo.demote.dq.max_hours",
    }
)
"""The ``promo.*`` key of every ``DemotionPolicy`` field."""

STAGE_POLICY_KEYS: Final = MappingProxyType(
    {
        "drawdown_soft_fraction": "promo.demote.drawdown.soft_fraction",
        "drawdown_hard_fraction": "promo.demote.drawdown.hard_fraction",
        "drawdown_action": "promo.demote.drawdown.action",
        "expectancy_action": "promo.demote.expectancy.action",
        "exec_incidents_max": "promo.demote.exec_incidents.max",
        "exec_incidents_window_days": "promo.demote.exec_incidents.window_days",
        "exec_incidents_action": "promo.demote.exec_incidents.action",
        "protection_failures_max": "promo.demote.protection_failures.max",
        "protection_failures_action": "promo.demote.protection_failures.action",
        "aal_max_hours": "promo.demote.aal.max_hours",
        "aal_action": "promo.demote.aal.action",
        "dq_max_hours": "promo.demote.dq.max_hours",
        "dq_action": "promo.demote.dq.action",
        "slip_error": "promo.demote.slip_error",
        "slip_error_action": "promo.demote.slip_error.action",
    }
)
"""The ``promo.*`` key of every ``StageDemotionPolicy`` field."""

_STAGE_UNIT_NS: Final = MappingProxyType(
    {
        "exec_incidents_max": 1,
        "exec_incidents_window_days": NS_PER_DAY,
        "protection_failures_max": 1,
        "aal_max_hours": NS_PER_HOUR,
        "dq_max_hours": NS_PER_HOUR,
    }
)
"""The whole-number fields of ``StageDemotionPolicy``: nanoseconds per unit (1 for a count)."""

_STAGE_FRACTIONS: Final = frozenset({"drawdown_soft_fraction", "drawdown_hard_fraction"})


class DemoteRefusal(StrEnum):
    """Why an input was refused. POLICY_INCOMPLETE is the project code ``SYS.POLICY_INCOMPLETE``."""

    POLICY_INCOMPLETE = "SYS.POLICY_INCOMPLETE"
    VALUE_INVALID = "VALUE_INVALID"
    TIMES_UNSORTED = "TIMES_UNSORTED"
    TIMES_DUPLICATE = "TIMES_DUPLICATE"
    TIME_IN_FUTURE = "TIME_IN_FUTURE"


class DemoteError(ValueError):
    """An input this module refuses; ``code`` says why and ``field`` names the input."""

    def __init__(self, code: DemoteRefusal, field: str) -> None:
        super().__init__(f"{code.value}: {field}")
        self.code = code
        self.field = field


def action_rank(action: DemotionAction) -> int:
    """0 for NONE, 1 for THROTTLE, 2 for OFF."""
    return _ACTION_RANK[action]


def strictest(actions: Sequence[DemotionAction]) -> DemotionAction:
    """The strictest of ``actions``; NONE when there is none."""
    result = DemotionAction.NONE
    for action in actions:
        if _ACTION_RANK[action] > _ACTION_RANK[result]:
            result = action
    return result


def strictest_rung(actions: Sequence[RungAction]) -> RungAction | None:
    """The strictest of ``actions`` (PAPER above ONE_RUNG); ``None`` when there is none.

    This is the register strictness of LR-32, not the landing rung: see ``stage_landing``.
    """
    result: RungAction | None = None
    for action in actions:
        if result is None or _RUNG_RANK[action] > _RUNG_RANK[result]:
            result = action
    return result


@dataclass(frozen=True, slots=True)
class DemotionPolicy:
    """The keys of the plan 5.9 table. ``None`` is a missing key: ``SYS.POLICY_INCOMPLETE``.

    Every field defaults to the missing key, so ``DemotionPolicy()`` and every record with a
    missing or invalid value refuse at construction, naming the first such field.
    """

    exec_incidents_window_days: int | None = None
    exec_incidents_max: int | None = None
    role_quorum_max_hours: int | None = None
    dq_max_hours: int | None = None

    def __post_init__(self) -> None:
        _read_demotion_policy(self)


@dataclass(frozen=True, slots=True)
class DemotionFacts:
    """What is known about one version at ``now_ns`` (all times in integer nanoseconds).

    ``role_quorum_lost_since_ns`` is the start of the current loss of the role quorum, the
    deciding roles of the brain plan being filled (FINAL, RISK and one BULL or BEAR). It is not
    the AAL: the desk takes it from the role quorum, never from the provider states (reading 3).
    """

    cusum_off: bool
    rb4: bool
    protection_failure: bool
    exec_incident_times_ns: tuple[int, ...]
    role_quorum_lost_since_ns: int | None
    is_brain_plan_family: bool
    dq_failing_since_ns: int | None
    now_ns: int


@dataclass(frozen=True, slots=True)
class DemotionDecision:
    """The strictest action and every trigger that fired, in ``DemotionTrigger`` order."""

    action: DemotionAction
    fired: tuple[DemotionTrigger, ...]


@dataclass(frozen=True, slots=True)
class StageDemotionPolicy:
    """The keys of the LR 8.5 table (``STAGE_POLICY_KEYS``). ``None`` is a missing key.

    Fractions and ``slip_error`` are finite ``Decimal`` values above 0 (a fraction at most 1);
    counts and hours are whole numbers of at least 1; an action is a ``RungAction`` or its exact
    text. Every field defaults to the missing key, so ``StageDemotionPolicy()`` and every record
    with a missing or invalid value refuse at construction, naming the first such field.
    """

    drawdown_soft_fraction: Decimal | None = None
    drawdown_hard_fraction: Decimal | None = None
    drawdown_action: RungAction | str | None = None
    expectancy_action: RungAction | str | None = None
    exec_incidents_max: int | None = None
    exec_incidents_window_days: int | None = None
    exec_incidents_action: RungAction | str | None = None
    protection_failures_max: int | None = None
    protection_failures_action: RungAction | str | None = None
    aal_max_hours: int | None = None
    aal_action: RungAction | str | None = None
    dq_max_hours: int | None = None
    dq_action: RungAction | str | None = None
    slip_error: Decimal | None = None
    slip_error_action: RungAction | str | None = None

    def __post_init__(self) -> None:
        _read_stage_policy(self)


@dataclass(frozen=True, slots=True)
class StageDemotionFacts:
    """What is known about one version at ``now_ns`` for the LR 8.5 table.

    * ``drawdown_fraction`` is the drawdown of the version's stage book, a ``Decimal`` of at least
      0. A drawdown above 1 (a loss beyond the peak equity of the book) is accepted and fires:
      refusing it would block a demotion.
    * ``expectancy_cusum_alarm`` is LE1's alarm.
    * ``protection_failure_count`` is the count the desk supplies. Reading 5, for the owner: the
      desk counts the protection failures on rows recorded after the later of the version's last
      demotion and its entry into its current stage (LR-27), never over the version's lifetime.
    * ``aal_below_full_since_ns`` is the start of the current AAL level below AI_FULL, taken from
      the provider states the AAL aggregates (fewer than two families READY, GLOSSARY D-13), never
      from the role quorum (reading 3).
    * ``real_fills_exist`` says whether real fills exist to compare the slippage model with. With
      real fills ``slip_error`` is required (``None`` is refused); without them it must be
      ``None`` (an error is refused): PAPER and SHADOW fills are modelled (LR 8.4).

    There is no family fact: every LR 8.5 row, the AAL row included, applies to every version
    (reading 3).
    """

    drawdown_fraction: Decimal
    expectancy_cusum_alarm: bool
    exec_incident_times_ns: tuple[int, ...]
    protection_failure_count: int
    aal_below_full_since_ns: int | None
    dq_failing_since_ns: int | None
    real_fills_exist: bool
    slip_error: Decimal | None
    now_ns: int


@dataclass(frozen=True, slots=True)
class StageDemotion:
    """The strictest rung action (``None``: nothing fired) and every fired trigger with its action.

    ``fired`` is in ``StageTrigger`` order; each entry is ``(trigger, action of that trigger)``.
    ``action`` is the register strictness (LR-32); the rung the version lands on is
    ``stage_landing(current, this result)``.
    """

    action: RungAction | None
    fired: tuple[tuple[StageTrigger, RungAction], ...]


@dataclass(frozen=True, slots=True)
class _DemotionLimits:
    incident_window_ns: int
    incidents_max: int
    quorum_ns: int
    dq_ns: int


@dataclass(frozen=True, slots=True)
class _StageLimits:
    soft: Decimal
    hard: Decimal
    incident_window_ns: int
    incidents_max: int
    protection_max: int
    aal_ns: int
    dq_ns: int
    slip: Decimal
    actions: Mapping[StageTrigger, RungAction]


def _policy_int(value: object, field: str, minimum: int) -> int:
    """A policy value: a whole number of at least ``minimum``, else SYS.POLICY_INCOMPLETE."""
    if type(value) is not int or value < minimum:
        raise DemoteError(DemoteRefusal.POLICY_INCOMPLETE, field)
    return value


def _policy_fraction(value: object, field: str) -> Decimal:
    """A policy fraction: a finite ``Decimal`` above 0 and at most 1, else SYS.POLICY_INCOMPLETE."""
    if type(value) is not Decimal or not value.is_finite() or not _ZERO < value <= _ONE:
        raise DemoteError(DemoteRefusal.POLICY_INCOMPLETE, field)
    return value


def _policy_positive(value: object, field: str) -> Decimal:
    """A policy threshold: a finite ``Decimal`` above 0, else SYS.POLICY_INCOMPLETE."""
    if type(value) is not Decimal or not value.is_finite() or value <= _ZERO:
        raise DemoteError(DemoteRefusal.POLICY_INCOMPLETE, field)
    return value


def _policy_action(value: object, field: str) -> RungAction:
    """A ``promo.demote.<trigger>.action``: a ``RungAction`` or its exact text."""
    if type(value) is RungAction:
        return value
    if type(value) is str and value in RungAction.__members__ and RungAction[value].value == value:
        return RungAction[value]
    raise DemoteError(DemoteRefusal.POLICY_INCOMPLETE, field)


def _mapping_count(value: object, key: str, unit_ns: int) -> int:
    """A count, hour or day value of a ``promo.*`` mapping: an integral ``Decimal`` of at least 0.

    The bound is checked before ``int()``: a value whose count, or whose hours or days in
    nanoseconds (``unit_ns`` per unit), exceeds ``2**63 - 1`` is refused, so a value such as
    ``Decimal('1E+999999999')`` never becomes a Python ``int``.
    """
    if type(value) is not Decimal or not value.is_finite() or value < _ZERO:
        raise DemoteError(DemoteRefusal.POLICY_INCOMPLETE, key)
    if value > _INT64_MAX // unit_ns or value != value.to_integral_value():
        raise DemoteError(DemoteRefusal.POLICY_INCOMPLETE, key)
    return int(value)


def _time_ns(value: object, field: str) -> int:
    if type(value) is not int or value < 0:
        raise DemoteError(DemoteRefusal.VALUE_INVALID, field)
    return value


def _optional_time(value: object, field: str) -> int | None:
    """``None`` (the state does not hold) or a time in nanoseconds; checked even if unused."""
    if value is None:
        return None
    return _time_ns(value, field)


def _count(value: object, field: str) -> int:
    if type(value) is not int or value < 0:
        raise DemoteError(DemoteRefusal.VALUE_INVALID, field)
    return value


def _decimal_fact(value: object, field: str) -> Decimal:
    if type(value) is not Decimal or not value.is_finite() or value < _ZERO:
        raise DemoteError(DemoteRefusal.VALUE_INVALID, field)
    return value


def _flag(value: object, field: str) -> bool:
    if type(value) is not bool:
        raise DemoteError(DemoteRefusal.VALUE_INVALID, field)
    return value


def _slip_fact(value: object, *, real_fills: bool) -> Decimal | None:
    """The slippage-model error: required when real fills exist, ``None`` when none exist."""
    field = "slip_error"
    if value is None:
        if real_fills:  # a missing measurement is never read as "no fills"
            raise DemoteError(DemoteRefusal.VALUE_INVALID, field)
        return None
    if not real_fills:  # a modelled fill is never compared as a real one
        raise DemoteError(DemoteRefusal.VALUE_INVALID, field)
    return _decimal_fact(value, field)


def _lasted(since_ns: int | None, now_ns: int, span_ns: int) -> bool:
    """Has the state that began at ``since_ns`` lasted ``span_ns`` or more (a future start: yes)?"""
    if since_ns is None:
        return False
    return since_ns > now_ns or now_ns - since_ns >= span_ns


def _incidents_in_window(times: object, now_ns: int, window_ns: int) -> int:
    """How many incident times lie at most ``window_ns`` before ``now_ns`` (or after it)."""
    field = "exec_incident_times_ns"
    if type(times) is not tuple:
        raise DemoteError(DemoteRefusal.VALUE_INVALID, field)
    inside = 0
    for raw in times:
        at_ns = _time_ns(raw, field)
        if at_ns > now_ns or now_ns - at_ns <= window_ns:
            inside += 1
    return inside


def _read_demotion_policy(policy: DemotionPolicy) -> _DemotionLimits:
    """Every key of the plan 5.9 table, in field order (the first bad one is named)."""
    window_days = _policy_int(policy.exec_incidents_window_days, "exec_incidents_window_days", 1)
    incidents_max = _policy_int(policy.exec_incidents_max, "exec_incidents_max", 1)
    quorum_hours = _policy_int(policy.role_quorum_max_hours, "role_quorum_max_hours", 1)
    dq_hours = _policy_int(policy.dq_max_hours, "dq_max_hours", 1)
    return _DemotionLimits(
        incident_window_ns=window_days * NS_PER_DAY,
        incidents_max=incidents_max,
        quorum_ns=quorum_hours * NS_PER_HOUR,
        dq_ns=dq_hours * NS_PER_HOUR,
    )


def _read_stage_policy(policy: StageDemotionPolicy) -> _StageLimits:
    """Every key of the LR 8.5 table, in field order (the first bad one is named)."""
    soft = _policy_fraction(policy.drawdown_soft_fraction, "drawdown_soft_fraction")
    hard = _policy_fraction(policy.drawdown_hard_fraction, "drawdown_hard_fraction")
    if hard < soft:  # reading 2: the hard threshold is the strict side of the same column
        raise DemoteError(DemoteRefusal.POLICY_INCOMPLETE, "drawdown_hard_fraction")
    drawdown = _policy_action(policy.drawdown_action, "drawdown_action")
    expectancy = _policy_action(policy.expectancy_action, "expectancy_action")
    incidents_max = _policy_int(policy.exec_incidents_max, "exec_incidents_max", 1)
    window_days = _policy_int(policy.exec_incidents_window_days, "exec_incidents_window_days", 1)
    incidents = _policy_action(policy.exec_incidents_action, "exec_incidents_action")
    protection_max = _policy_int(policy.protection_failures_max, "protection_failures_max", 1)
    protection = _policy_action(policy.protection_failures_action, "protection_failures_action")
    aal_hours = _policy_int(policy.aal_max_hours, "aal_max_hours", 1)
    aal = _policy_action(policy.aal_action, "aal_action")
    dq_hours = _policy_int(policy.dq_max_hours, "dq_max_hours", 1)
    dq = _policy_action(policy.dq_action, "dq_action")
    slip = _policy_positive(policy.slip_error, "slip_error")
    slip_action = _policy_action(policy.slip_error_action, "slip_error_action")
    actions = {
        StageTrigger.DRAWDOWN_SOFT: drawdown,
        StageTrigger.DRAWDOWN_HARD: RungAction.PAPER,  # reading 2
        StageTrigger.EXPECTANCY: expectancy,
        StageTrigger.EXEC_INCIDENTS: incidents,
        StageTrigger.PROTECTION_FAILURES: protection,
        StageTrigger.AAL: aal,
        StageTrigger.DQ: dq,
        StageTrigger.SLIP_ERROR: slip_action,
    }
    return _StageLimits(
        soft=soft,
        hard=hard,
        incident_window_ns=window_days * NS_PER_DAY,
        incidents_max=incidents_max,
        protection_max=protection_max,
        aal_ns=aal_hours * NS_PER_HOUR,
        dq_ns=dq_hours * NS_PER_HOUR,
        slip=slip,
        actions=MappingProxyType(actions),
    )


def _mapping_value(field: str, key: str, value: object) -> int | Decimal | RungAction:
    """One ``promo.*`` value of ``StageDemotionPolicy.<field>``, refused naming ``key``."""
    unit_ns = _STAGE_UNIT_NS.get(field)
    if unit_ns is not None:
        return _policy_int(_mapping_count(value, key, unit_ns), key, 1)
    if field in _STAGE_FRACTIONS:
        return _policy_fraction(value, key)
    if field == "slip_error":
        return _policy_positive(value, key)
    return _policy_action(value, key)


def _policy_record[P](
    build: Callable[..., P], keys: Mapping[str, str], read: Mapping[str, object]
) -> P:
    """One policy record from the values read by key; a refusal names the ``promo.*`` key."""
    try:
        return build(**{field: read[key] for field, key in keys.items()})
    except DemoteError as refused:
        raise DemoteError(refused.code, keys[refused.field]) from refused


def demotion_policies_from_values(
    values: Mapping[str, object],
) -> tuple[DemotionPolicy, StageDemotionPolicy]:
    """Both demotion policies from one ``promo.*`` mapping, each key read exactly once.

    Every key of ``STAGE_POLICY_KEYS`` is read once, in that order, and the plan 5.9 record takes
    its four keys from the same values, so a shared key never lands differently in the two
    records. Counts, hours and days are integral ``Decimal`` values of at least 0, bounded before
    ``int()`` (``2**63 - 1`` for a count, or for hours or days in nanoseconds), then at least 1
    as each record requires; fractions and ``slip_error`` are finite ``Decimal`` values in their
    record's domain; actions are ``RungAction`` text. A missing key, a value of another type or a
    value outside its domain refuses with ``SYS.POLICY_INCOMPLETE`` naming the key (each key in
    turn, then a hard drawdown fraction below the soft one, reading 2); nothing has a default. On
    a refusal both tables have no policy and both refuse: the desk applies OFF for the size,
    records PAPER in the register and lands the version with ``refused_landing(current)``, never
    with ``demotion_target(current, PAPER)`` (reading 6).
    """
    read: dict[str, object] = {}
    for field, key in STAGE_POLICY_KEYS.items():
        read[key] = _mapping_value(field, key, values.get(key))
    stage = _policy_record(StageDemotionPolicy, STAGE_POLICY_KEYS, read)
    demotion = _policy_record(DemotionPolicy, DEMOTION_POLICY_KEYS, read)
    return demotion, stage


def demotion_decision(facts: DemotionFacts, policy: DemotionPolicy) -> DemotionDecision:
    """Plan 5.9: every fired trigger and the strictest of their actions, at once.

    The whole policy is read before any fact, so a missing value refuses the decision even when
    the trigger that uses it would not have fired. Every fact is checked before any trigger is
    decided, including ``role_quorum_lost_since_ns`` of a family without brain plans. On a
    refusal the desk applies OFF, the strictest action of this table: a demotion never waits
    (LR-27, LR-47; reading 6).
    """
    limits = _read_demotion_policy(policy)
    now_ns = _time_ns(facts.now_ns, "now_ns")
    incidents = _incidents_in_window(
        facts.exec_incident_times_ns, now_ns, limits.incident_window_ns
    )
    quorum_since = _optional_time(facts.role_quorum_lost_since_ns, "role_quorum_lost_since_ns")
    brain = _flag(facts.is_brain_plan_family, "is_brain_plan_family")
    dq_since = _optional_time(facts.dq_failing_since_ns, "dq_failing_since_ns")
    state = {
        DemotionTrigger.CUSUM_OFF: _flag(facts.cusum_off, "cusum_off"),
        DemotionTrigger.RB4: _flag(facts.rb4, "rb4"),
        DemotionTrigger.PROTECTION_FAILURE: _flag(facts.protection_failure, "protection_failure"),
        DemotionTrigger.EXECUTION_INCIDENT: incidents >= limits.incidents_max,
        DemotionTrigger.ROLE_QUORUM_LOST: brain and _lasted(quorum_since, now_ns, limits.quorum_ns),
        DemotionTrigger.DATA_QUALITY_FAILURE: _lasted(dq_since, now_ns, limits.dq_ns),
    }
    fired = tuple(trigger for trigger in DemotionTrigger if state[trigger])
    return DemotionDecision(
        action=strictest([TRIGGER_ACTION[trigger] for trigger in fired]), fired=fired
    )


def stage_demotion(facts: StageDemotionFacts, policy: StageDemotionPolicy) -> StageDemotion:
    """LR 8.5: every fired trigger with its rung action and the strictest of them, at once.

    The whole policy is read before any fact and every fact is checked before any trigger is
    decided, so a missing or bad value refuses even where its trigger would not have fired. A
    result lands with ``stage_landing``. On a refusal the desk records PAPER, the strictest action
    of this table, in the register and lands the version with ``refused_landing(current)``, the
    lowest landing of both actions, never with ``demotion_target(current, PAPER)``, which would
    leave OBSERVE and PAPER above a healthy ONE_RUNG landing: a demotion never waits (LR-27,
    LR-47; reading 6).
    """
    limits = _read_stage_policy(policy)
    now_ns = _time_ns(facts.now_ns, "now_ns")
    drawdown = _decimal_fact(facts.drawdown_fraction, "drawdown_fraction")
    alarm = _flag(facts.expectancy_cusum_alarm, "expectancy_cusum_alarm")
    incidents = _incidents_in_window(
        facts.exec_incident_times_ns, now_ns, limits.incident_window_ns
    )
    failures = _count(facts.protection_failure_count, "protection_failure_count")
    aal_since = _optional_time(facts.aal_below_full_since_ns, "aal_below_full_since_ns")
    dq_since = _optional_time(facts.dq_failing_since_ns, "dq_failing_since_ns")
    real_fills = _flag(facts.real_fills_exist, "real_fills_exist")
    slip = _slip_fact(facts.slip_error, real_fills=real_fills)
    state = {
        StageTrigger.DRAWDOWN_SOFT: drawdown >= limits.soft,
        StageTrigger.DRAWDOWN_HARD: drawdown >= limits.hard,
        StageTrigger.EXPECTANCY: alarm,
        StageTrigger.EXEC_INCIDENTS: incidents >= limits.incidents_max,
        StageTrigger.PROTECTION_FAILURES: failures >= limits.protection_max,
        StageTrigger.AAL: _lasted(aal_since, now_ns, limits.aal_ns),  # every version (reading 3)
        StageTrigger.DQ: _lasted(dq_since, now_ns, limits.dq_ns),
        StageTrigger.SLIP_ERROR: slip is not None and slip >= limits.slip,
    }
    fired = tuple((trigger, limits.actions[trigger]) for trigger in StageTrigger if state[trigger])
    return StageDemotion(action=strictest_rung([action for _, action in fired]), fired=fired)


def _stage_of(value: object, field: str) -> Stage:
    """``value`` as a ``Stage`` of the closed set; a wrong spelling or a non-text is refused."""
    if type(value) is Stage:
        return value
    if type(value) is str and value in Stage.__members__ and Stage[value].value == value:
        return Stage[value]
    raise DemoteError(DemoteRefusal.VALUE_INVALID, field)


def _fired_actions(result: object) -> tuple[RungAction, ...]:
    """The distinct fired actions of a ``StageDemotion`` (in ``RungAction`` order), checked.

    Anything ``stage_demotion`` could not have produced is refused: another type, a fired entry
    that is not a ``(StageTrigger, RungAction)`` pair, or an ``action`` that is not the strictest
    fired action.
    """
    field = "result"
    if type(result) is not StageDemotion:
        raise DemoteError(DemoteRefusal.VALUE_INVALID, field)
    fired: object = result.fired
    if type(fired) is not tuple:
        raise DemoteError(DemoteRefusal.VALUE_INVALID, field)
    actions: list[RungAction] = []
    for entry in fired:
        if type(entry) is not tuple or len(entry) != _PAIR:
            raise DemoteError(DemoteRefusal.VALUE_INVALID, field)
        trigger, action = entry
        if type(trigger) is not StageTrigger or type(action) is not RungAction:
            raise DemoteError(DemoteRefusal.VALUE_INVALID, field)
        actions.append(action)
    if result.action is not strictest_rung(actions):
        raise DemoteError(DemoteRefusal.VALUE_INVALID, field)
    return tuple(action for action in RungAction if action in actions)


def _lowest_landing(current: Stage, targets: Sequence[DemotionTarget]) -> DemotionTarget:
    """The lowest decided stage of ``targets`` from a rung ``current`` (reading 4).

    ``targets`` are the ``demotion_target`` results of the fired actions at ``current``. An
    UNDECIDED_FIRST_LIVE lies at or above ``_UNDECIDED_FLOOR``: a decided stage at or below it
    wins, a decided stage above it leaves the landing undecided.
    """
    lowest: Stage | None = None
    undecided = False
    for target in targets:
        if target.outcome is DemotionOutcome.UNDECIDED_FIRST_LIVE:
            undecided = True
        elif target.stage is not None and (
            lowest is None or rung_index(target.stage) < rung_index(lowest)
        ):
            lowest = target.stage
    if undecided and (lowest is None or rung_index(lowest) > rung_index(_UNDECIDED_FLOOR)):
        return DemotionTarget(DemotionOutcome.UNDECIDED_FIRST_LIVE, None)
    if lowest is None or rung_index(lowest) >= rung_index(current):
        return DemotionTarget(DemotionOutcome.UNCHANGED, current)
    return DemotionTarget(DemotionOutcome.MOVED, lowest)


def stage_landing(current: Stage | str, result: StageDemotion) -> DemotionTarget:
    """The stage a version at ``current`` lands on after the LR 8.5 ``result`` (reading 4).

    ``current`` is parsed through the closed ``Stage`` set and ``result`` must be a
    ``StageDemotion`` as ``stage_demotion`` produces it; both are checked before anything is
    decided, so a misspelt stage or a forged result refuses with ``VALUE_INVALID`` even at
    RETIRED. RETIRED gives RETIRED_TERMINAL; no fired trigger gives UNCHANGED at ``current``.
    Otherwise ``demotion_target(current, action)`` is applied to each distinct fired action and the
    decided stage with the lowest rung is taken: MOVED when it lies below ``current``, UNCHANGED
    when it does not. An UNDECIDED_FIRST_LIVE never hides a decided PAPER, and a decided stage
    above PAPER never hides an UNDECIDED_FIRST_LIVE. ``result.action`` (the register strictness)
    is not the landing: PAPER is UNCHANGED at OBSERVE and PAPER while ONE_RUNG moves them down.
    On a refusal for ``result`` the desk lands the version with ``refused_landing(current)``, the
    lowest landing of both actions; on a refusal for ``current`` there is no rung to land on, and
    the desk holds every upward move, stops new entries of the version (OFF, the strictest action
    of plan 5.9) and alerts (reading 6).
    """
    here = _stage_of(current, "current")
    actions = _fired_actions(result)
    return _landing(here, actions)


def refused_landing(current: Stage | str) -> DemotionTarget:
    """The stage a version at ``current`` lands on when its LR 8.5 answer is refused (reading 6).

    A refused ``stage_demotion``, a ``stage_landing`` refused for its ``result`` or a refused
    ``demotion_policies_from_values`` gives no fired row to land with. The register records
    PAPER, the strictest action, but the version lands at the lowest landing of every action of
    the table: ``stage_landing(current, r)`` for a result ``r`` with one ONE_RUNG row and one
    PAPER row fired. LAB is UNCHANGED at LAB, OBSERVE MOVED to LAB, PAPER MOVED to OBSERVE, and
    SHADOW, CONTROLLED_LIVE and FULL_LIVE MOVED to PAPER; RETIRED is RETIRED_TERMINAL. So the
    landing never lies above the landing of a healthy single trigger and never moves up, which
    ``demotion_target(current, PAPER)`` alone breaks at OBSERVE and PAPER. ``current`` is parsed
    through the closed ``Stage`` set: a stage outside it is refused with ``VALUE_INVALID``, and
    with no rung to land on the desk holds every upward move, stops new entries of the version
    (OFF, the strictest action of plan 5.9) and alerts.
    """
    here = _stage_of(current, "current")
    return _landing(here, _EVERY_RUNG_ACTION)


def _landing(here: Stage, actions: Sequence[RungAction]) -> DemotionTarget:
    """The landing at ``here`` of the distinct fired ``actions`` (reading 4)."""
    if here is Stage.RETIRED:
        return DemotionTarget(DemotionOutcome.RETIRED_TERMINAL, None)
    if not actions:
        return DemotionTarget(DemotionOutcome.UNCHANGED, here)
    return _lowest_landing(here, [demotion_target(here, action) for action in actions])


def retire_due(
    demotion_times_ns: Sequence[int],
    now_ns: int,
    max_demotions: int | None,
    window_days: int | None,
) -> bool:
    """True iff at least ``max_demotions`` demotions lie at most ``window_days`` before ``now_ns``.

    ``demotion_times_ns`` is the version's demotion history, strictly ascending and not after
    ``now_ns``; anything else is refused. Both keys are required (no default). A time after
    ``now_ns`` is refused here although the demotion tables count it as fired (the clock
    asymmetry of the module docstring). On a refusal the desk allows no upward move and no
    re-promotion while demotions still apply; it never retires the version and never clears its
    demotion count on a refusal, and it alerts (reading 6).
    """
    limit = _policy_int(max_demotions, "max_demotions", 1)
    window_ns = _policy_int(window_days, "window_days", 1) * NS_PER_DAY
    now = _time_ns(now_ns, "now_ns")
    inside = 0
    previous: int | None = None
    for raw in demotion_times_ns:
        at_ns = _time_ns(raw, "demotion_times_ns")
        if previous is not None and at_ns == previous:
            raise DemoteError(DemoteRefusal.TIMES_DUPLICATE, "demotion_times_ns")
        if previous is not None and at_ns < previous:
            raise DemoteError(DemoteRefusal.TIMES_UNSORTED, "demotion_times_ns")
        if at_ns > now:
            raise DemoteError(DemoteRefusal.TIME_IN_FUTURE, "demotion_times_ns")
        previous = at_ns
        if now - at_ns <= window_ns:
            inside += 1
    return inside >= limit


def repromotion_allowed(now_ns: int, last_demotion_ns: int | None, cooldown_s: int | None) -> bool:
    """May the version be judged for promotion again: the cooldown since its last demotion is over.

    A version that was never demoted (``None``) has no cooldown. The cooldown ends exactly
    ``cooldown_s`` seconds after the demotion (that instant is allowed, one nanosecond earlier is
    not). A demotion after ``now_ns`` is refused, although the demotion tables count such a time
    as fired (the clock asymmetry of the module docstring). On a refusal the desk allows no
    re-promotion (reading 6), never reading the refusal as an allowed re-promotion.
    """
    cooldown_ns = _policy_int(cooldown_s, "cooldown_s", 0) * NS_PER_SECOND
    now = _time_ns(now_ns, "now_ns")
    if last_demotion_ns is None:
        return True
    last = _time_ns(last_demotion_ns, "last_demotion_ns")
    if last > now:
        raise DemoteError(DemoteRefusal.TIME_IN_FUTURE, "last_demotion_ns")
    return now - last >= cooldown_ns


def evidence_rows_after(demotion_ns: int, row_times_ns: Sequence[int]) -> tuple[int, ...]:
    """The row times recorded strictly after the demotion, in their given order.

    A row recorded at the demotion instant itself belongs to the evidence that was demoted. On a
    refusal the desk takes no row as evidence (reading 6).
    """
    demotion = _time_ns(demotion_ns, "demotion_ns")
    return tuple(at_ns for at_ns in row_times_ns if _time_ns(at_ns, "row_times_ns") > demotion)


TEMPLATE_PLAN59_DEMOTION: Final = DemotionPolicy(
    exec_incidents_window_days=30,
    exec_incidents_max=1,
    role_quorum_max_hours=72,
    dq_max_hours=12,
)
"""Plan 5.9 (30 d, 72 h, 12 h) with LR 8.5 ``exec_incidents.max`` 1: proposed, never a fallback."""

TEMPLATE_LR85_STAGE: Final = StageDemotionPolicy(
    drawdown_soft_fraction=Decimal("0.08"),
    drawdown_hard_fraction=Decimal("0.15"),
    drawdown_action=RungAction.ONE_RUNG,
    expectancy_action=RungAction.ONE_RUNG,
    exec_incidents_max=1,
    exec_incidents_window_days=30,
    exec_incidents_action=RungAction.ONE_RUNG,
    protection_failures_max=1,
    protection_failures_action=RungAction.PAPER,
    aal_max_hours=72,
    aal_action=RungAction.ONE_RUNG,
    dq_max_hours=12,
    dq_action=RungAction.ONE_RUNG,
    slip_error=Decimal("0.50"),
    slip_error_action=RungAction.ONE_RUNG,
)
"""The LR 8.5 proposed defaults and actions (drawdown: reading 2): proposed, never a fallback."""
