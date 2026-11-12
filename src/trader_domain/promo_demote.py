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
  trigger and never upward. ``refusal_episode_landing(current, first_in_episode=...,
  entries=..., stage_entered_ns=...)`` applies it at the first evaluation of a refusal episode,
  and only when the version has no REFUSAL entry since its entry into its current stage; it
  holds the stage at every other evaluation (reading 6).
* ``trigger_demotion_times(entries)`` reads the version's demotion history, one ``DemotionEntry``
  per demotion event with its ``DemotionCause`` (TRIGGER, CONTINUATION or REFUSAL), and gives the
  times of the TRIGGER entries: the history ``retire_due`` counts. A demotion event is one
  evaluation at which a fired trigger lowered the version's rung or size, or a refusal episode's
  landing moved it. A held plan 5.9 action writes no entry, so a plan 5.9 condition that
  persists is one event. A DQ or AAL condition of LR 8.5 that persists lowers the rung again
  after each full ``dq_max_hours`` or ``aal_max_hours`` on each new stage (reading 5): every such
  landing is an event, and the landings caused only by one onset of the condition count at most
  one TRIGGER entry, every later one being a CONTINUATION entry (reading 6).
  ``demotion_entry`` gives the entry of an evaluation with a healthy LR 8.5 answer.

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
   then UNDECIDED_FIRST_LIVE. That UNDECIDED_FIRST_LIVE is bounded above by the lowest decided
   stage beside it, a reading for the owner: the desk resolves it no higher than that stage, so
   one more fired trigger still never lands a version higher. Today's ``demotion_target`` cannot
   reach this case: from FULL_LIVE its only decided stage is PAPER.
5. The counting period of the LR 8.5 facts, a reading for the owner. The period of a version
   starts at its entry into its current stage by a promotion or by the landing of a fired
   trigger (LR-27, "rows recorded after the demotion"): a TRIGGER or CONTINUATION landing that
   moved the version down (reading 6). A fact that still holds after a landing would otherwise
   fire its row again on the new stage at the next evaluation and walk the version down until it
   is retired: one execution incident at CONTROLLED_LIVE (template max 1, window 30 days) would
   land it on SHADOW, PAPER and OBSERVE at three evaluations, three demotions inside 90 days
   (rereview p16 r4).

   Nothing else restarts the period (review p16 r5). A held action of either table writes no
   demotion entry (reading 6) and leaves the period where it is. A plan 5.9 action that rises
   while the stage stays is a demotion event (reading 6) but moves no rung, and it leaves the
   period where it is too: restarting it there would drop the LR 8.5 facts recorded before a
   size-only demotion and delay a rung demotion. RB4 rising while the AAL has been below AI_FULL
   for 60 h would put the AAL row (72 h) 72 h away instead of 12 h, the loose side (INV-05). A
   REFUSAL landing leaves the period where it is as well (rereview p16 r5): a refusal never
   removes a trigger from the retirement count. The first healthy evaluation after a refusal
   episode judges both tables' facts over the period that was current at the start of the
   episode, never from the REFUSAL landing, so a fact that would have fired a row at the first
   evaluation of the episode fires it then, and its landing is a TRIGGER entry (reading 6).

   A DQ or AAL condition that persists after a landing reaches its full ``dq_max_hours`` or
   ``aal_max_hours`` on the new stage and lowers the rung again then (rereview p16 r5): one DQ
   failure of 36 h lands a CONTROLLED_LIVE version on SHADOW, PAPER and OBSERVE at 12, 24 and
   36 h, and one AAL level below AI_FULL for 9 days at 72, 144 and 216 h. Each landing is a
   demotion for the cooldown, the evidence rows after it and this period, but the landings
   caused only by one onset of the condition (the same unclamped since-time) count at most one
   entry toward retirement: the first is a TRIGGER entry, every later one a CONTINUATION entry
   (reading 6). Counted as three TRIGGER entries, one data-quality failure of 36 h, or one
   system-wide AI_SINGLE level of 9 days, would retire the version (template 3 in 90 days): a
   retirement on one condition, where ``promo.retire.*`` counts demotions.

   - PROTECTION_FAILURES: LR 8.5 gives the row no window. The desk counts the protection
     failures on rows recorded after the start of the period, never over the version's lifetime:
     a lifetime count would fire the row again at once on every re-promoted version that ever had
     one emergency close; a narrower count would miss failures.
   - EXEC_INCIDENTS: the desk passes the incidents recorded after the start of the period, and
     the table counts those that lie within ``exec_incidents_window_days``.
   - AAL and DQ: each since-time is taken no earlier than the start of the period, so a
     condition that persists fires again only after another full ``aal_max_hours`` or
     ``dq_max_hours`` on the new stage, and that landing is a CONTINUATION entry when it is
     caused only by the same onset (reading 6). The desk also passes the unclamped onset of each
     condition to ``demotion_entry``.
   - The drawdown, the expectancy alarm and the slippage error are measured on the rows of the
     period as well: the drawdown from the peak of the stage book within the period, LE1's CUSUM
     and the slippage error over the fills recorded within it.

   This module takes the facts as given; the desk composition applies the period (LE13). Only an
   owner decision changes this period.

   Plan 5.9's facts are not cut by this period: its size action holds while its condition holds
   (an incident that lies within ``exec_incidents_window_days`` keeps THROTTLE; RB4, the CUSUM
   OFF level, a lost role quorum and a data-quality failure keep their action while they last),
   and a held action writes no demotion entry (reading 6). The one plan 5.9 fact with no window
   and no state of its own is ``protection_failure``. Its period is a reading for the owner: the
   flag says whether a protection failure (INV-01 emergency close) is recorded after the start
   of this period, and OFF holds while the period lasts. The landing of a fired trigger ends it,
   and the LR 8.5 protection row lands the version itself only where its count reaches
   ``protection_failures_max`` and its action moves the version: under the template PAPER a
   version at SHADOW, CONTROLLED_LIVE or FULL_LIVE lands on PAPER, where it is judged again.
   Where that row moves nothing, a reading for the owner (rereview p16 r5): at PAPER, OBSERVE
   and LAB the PAPER action is UNCHANGED (at LAB a ONE_RUNG action too), and with fewer failures
   than ``protection_failures_max`` the row does not fire. There OFF holds while the version
   stays on that stage, until another trigger's landing starts a new period, and the desk holds
   OFF and alerts for an owner act; it never lifts OFF by itself. A REFUSAL landing does not end
   the period. Over the version's lifetime the flag would keep it OFF on every later stage, with
   no rows recorded after the demotion to judge it again on: a retirement that
   ``promo.retire.*`` never decided. A shorter period would lift OFF on the stage where the
   failure happened.
6. A refusal is never an answer: the desk catches ``DemoteError`` and fails closed with the action
   each function's docstring names, and a fail-closed landing never lies above the landing of a
   healthy single trigger (reading 4, INV-05). A demotion never waits (LR-27, LR-47).

   - A refused ``demotion_decision`` is OFF, the strictest action of plan 5.9. It writes no
     demotion entry (one demotion event, below).
   - A refused ``stage_demotion`` records PAPER, the strictest action of LR 8.5, as the register
     action, but PAPER is not the landing: ``demotion_target(current, PAPER)`` leaves LAB,
     OBSERVE and PAPER UNCHANGED while one ONE_RUNG trigger moves OBSERVE to LAB and PAPER to
     OBSERVE, so a refusal landed with PAPER would stay higher than a healthy trigger (review
     p16 r4). The landing is ``refused_landing(current)``, the lowest landing of both actions:
     ``stage_landing(current, r)`` for a result ``r`` with one ONE_RUNG row and one PAPER row
     fired. LAB stays at LAB, OBSERVE lands on LAB, PAPER on OBSERVE, and SHADOW,
     CONTROLLED_LIVE and FULL_LIVE on PAPER; RETIRED stays terminal; nothing moves up. The desk
     lands with it at most once per refusal episode (below).
   - A ``stage_landing`` refused for its ``result`` is a refused LR 8.5 answer as well: PAPER in
     the register and ``refused_landing(current)``, at most once per refusal episode. A refused
     ``demotion_policies_from_values`` leaves both tables without a policy, so both refuse: OFF
     for the size, PAPER in the register and ``refused_landing(current)``, at most once per
     refusal episode, for the rung.
   - A ``stage_landing``, ``refused_landing``, ``refusal_episode_landing`` or ``demotion_entry``
     refused for ``current`` (outside the closed ``Stage`` set) has no rung to land on: the desk
     holds every upward move, stops new entries of the version (OFF, the strictest action of
     plan 5.9) and alerts. A ``refusal_episode_landing`` refused for ``entries`` or
     ``stage_entered_ns`` gives no history to decide on: the desk holds the stage and every
     upward move, keeps OFF and alerts, as for a refused ``trigger_demotion_times``.
   - The refusal episode, a reading for the owner (rereview p16 r4 and r5). A refusal episode is
     the run of consecutive evaluations of a version at which its LR 8.5 answer is refused (a
     refused ``stage_demotion``, a ``stage_landing`` refused for its ``result`` or a refused
     ``demotion_policies_from_values``); the first evaluation with a healthy answer ends it. The
     desk lands the version with ``refused_landing(current)`` at most once per refusal episode,
     at its first evaluation and only when the version has no REFUSAL entry since its entry into
     its current stage, and records a REFUSAL entry only where that landing is MOVED (one
     demotion event, below). While the refusal persists, the desk holds every upward move and
     every re-promotion, keeps OFF for new entries of the version and alerts; it never lands
     the version again. ``refusal_episode_landing(current, first_in_episode=..., entries=...,
     stage_entered_ns=...)`` is that rule. Re-applied at every evaluation, ``refused_landing``
     would walk one persisting refusal (a misspelt ``promo.demote.dq.action``, a missing
     slippage measurement) from FULL_LIVE to PAPER, OBSERVE and LAB. Applied at the first
     evaluation of every episode alone, it would walk a refusal that comes and goes (a flapping
     measurement) down the same way, one episode at a time. With the history, refusals alone
     land a version once: a new episode lands it again only after a promotion or the landing of
     a fired trigger has moved it since its last REFUSAL entry. A ``refusal_episode_landing``
     refused for ``first_in_episode`` alone is read as a first evaluation: the desk asks again
     with True, which lands only when the version has no REFUSAL entry since its entry into its
     current stage and holds otherwise, and the desk alerts. So a flag that stays refused never
     lands the version again either.
   - One demotion event, one entry, a reading for the owner (review p16 r5). A
     ``DemotionEntry`` is one demotion event: an evaluation of the version at which a fired
     trigger lowered its rung or its size, or at which a refusal episode's landing moved it.
     The desk writes at most one entry per evaluation (``retire_due`` refuses a repeated time)
     and none at any other evaluation.

     * A landing lowers the rung when it is MOVED, or UNDECIDED_FIRST_LIVE (every RD-Q-49
       candidate lies below FULL_LIVE, reading 4). An UNCHANGED landing (a fired row at LAB,
       PAPER alone at OBSERVE or at PAPER, an evaluation at which a refusal episode holds the
       stage) and RETIRED_TERMINAL lower nothing.
     * A plan 5.9 action lowers the size when it rises: it is stricter than the action of the
       last evaluation at which ``demotion_decision`` answered (NONE to THROTTLE, NONE to OFF,
       THROTTLE to OFF; NONE before the version's first evaluation). An action held at the same
       level, or one that falls, lowers nothing, however long its condition lasts: one execution
       incident keeps THROTTLE for ``exec_incidents_window_days`` (30 days in the template) and
       writes one entry, at the evaluation where THROTTLE first appears.
     * A refused ``demotion_decision`` writes no entry: its OFF is fail-closed, not a fired
       trigger, and moves no rung. The next answered decision rises or not against the last
       answered one. So a refusal never removes a TRIGGER entry, but it can add one, a reading
       for the owner on the strict side (rereview p16 r5): an execution incident that lands the
       version through its LR 8.5 row at an evaluation where ``demotion_decision`` is refused
       writes a TRIGGER entry there, and its THROTTLE rises at the next answered decision and
       writes a second one, where an answered decision would have risen with the landing.
     * The cause (``demotion_entry`` gives it for an evaluation with a healthy LR 8.5 answer).
       It is CONTINUATION when the only lowering there is a landing of the rung at which every
       fired LR 8.5 row is a DQ or AAL row whose onset (the unclamped since-time of its
       condition) an earlier entry already records: the landing continues a condition that
       already landed the version alone (reading 5). An entry whose landing lowered the rung and
       at which every fired LR 8.5 row is a DQ or AAL row records the onset of each
       (``DemotionEntry.dq_onset_ns``, ``.aal_onset_ns``), so the first such landing of an onset
       is a TRIGGER entry and every later landing caused only by it a CONTINUATION entry. A
       landing at which any other row fired records no onset: after it, the first landing
       caused only by that onset is still a TRIGGER entry, the strict side. The cause is
       TRIGGER at every other evaluation at which a fired trigger lowered the rung or the size:
       a plan 5.9 action that rose, or a healthy landing that moved the version. It is REFUSAL
       when the only lowering there is ``refused_landing(current)`` MOVED as a refusal
       episode's landing (``refusal_episode_landing``); a plan 5.9 action that rose there makes
       it TRIGGER. No REFUSAL entry is written at LAB or RETIRED, where that landing is
       UNCHANGED or RETIRED_TERMINAL, nor where the episode holds the stage.

     So a plan 5.9 condition that persists over many evaluations is one entry, and the landings
     caused only by one onset of a DQ or AAL condition count one TRIGGER entry. One TRIGGER
     entry per evaluation would retire a version on the third daily evaluation of one execution
     incident, and one per landing on one data-quality failure of 36 h (template 3 demotions in
     90 days). Only a TRIGGER or CONTINUATION entry whose landing moved the version starts the
     counting period of reading 5; a REFUSAL entry never does.
   - Retirement counts only TRIGGER demotions, a reading for the owner (rereview p16 r4 and r5).
     ``retire_due`` counts ``trigger_demotion_times(entries)``, so the version is never retired
     on a refusal or on a continuation. A REFUSAL or CONTINUATION entry is still a demotion for
     the cooldown and the evidence rows after the demotion (the strict side). A CONTINUATION
     landing starts the counting period of reading 5 like a TRIGGER landing. A REFUSAL landing
     does not, so a refusal never removes a trigger from the retirement count (reading 5): the
     first healthy evaluation after the episode judges both tables' facts over the period that
     was current at the start of the episode, and a fact that would have fired a row at the
     REFUSAL landing fires it then, with a TRIGGER entry.
   - A refused ``retire_due`` or ``trigger_demotion_times`` means no upward move and no
     re-promotion while demotions still apply; the version is never retired and its demotion
     count never cleared on a refusal, and the desk alerts.
   - A refused ``repromotion_allowed`` is no re-promotion; a refused ``evidence_rows_after``
     gives no evidence row.

Clock asymmetry. A time after ``now_ns`` (two clocks disagree) is counted as fired by
``demotion_decision`` and ``stage_demotion``: the uncertain reading takes the stricter side. The
same time is refused with ``TIME_IN_FUTURE`` by ``retire_due`` and ``repromotion_allowed``, and
the desk then takes their fail-closed actions of reading 6.

* ``retire_due``: retirement after ``max_demotions`` demotions inside ``window_days``
  (``promo.retire.*``), counted on ``trigger_demotion_times(entries)``: the TRIGGER demotion
  events of the version, one per evaluation at which a fired trigger lowered its rung or size,
  never one per evaluation at which a held action persists, and never its CONTINUATION or
  REFUSAL landings (reading 6). A demotion exactly ``window_days`` old still counts. Times that
  are unsorted, repeated or after ``now_ns`` are refused, never repaired.
* ``repromotion_allowed`` and ``evidence_rows_after``: a demoted version is judged again only
  after ``promo.cooldown_s.after_demotion`` and only on rows recorded strictly after the demotion
  (LR-27, LE13), the last ``DemotionEntry`` of any cause.

Missing policy values fail closed (plan section 8). Every field of ``DemotionPolicy`` and
``StageDemotionPolicy`` defaults to ``None``, the missing key. A record with a missing value, or a
value of another type or outside its domain, refuses at construction with
``SYS.POLICY_INCOMPLETE`` naming the first such field (so ``DemotionPolicy()`` refuses), and each
table reads its whole policy again before any fact. A whole-number value is at most
``(2**63 - 1) // unit``, where ``unit`` is 1 for a count and otherwise the nanoseconds of one
hour, one day or, for the cooldown, one second: a record built directly has the domain of the
same key read through the mapping. ``retire_due`` and ``repromotion_allowed`` take their keys
without a default. ``TEMPLATE_PLAN59_DEMOTION``, ``TEMPLATE_LR85_STAGE`` and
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
    2026-11-12; the fail-closed landing of a refusal, 2026-11-12; the refusal episode, the
    TRIGGER-only retirement history and one domain per key, 2026-11-13; one demotion event per
    entry and the period of the plan 5.9 protection flag, 2026-11-13; the CONTINUATION entry of
    one onset, the refusal history and the period a REFUSAL landing keeps, 2026-11-13). The keys
    are plain parameters here; the desk that reads ``promo.*`` through the injected settings
    binds them (LE13).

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
_PER_COUNT: Final = 1
"""The unit of a count in ``_policy_int``: one count is one unit (no nanoseconds)."""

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
"""Reading 6: a refused LR 8.5 answer lands, once per refusal episode, as if every action of the
table had fired."""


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

_TRIGGER_POSITION: Final = MappingProxyType(
    {trigger: position for position, trigger in enumerate(StageTrigger)}
)
"""The position of each LR 8.5 row in ``StageTrigger`` order, the order of ``fired``."""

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
        "exec_incidents_max": _PER_COUNT,
        "exec_incidents_window_days": NS_PER_DAY,
        "protection_failures_max": _PER_COUNT,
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

    Each value is a whole number of at least 1 and at most ``(2**63 - 1) // unit``: the count
    ``exec_incidents_max`` with unit 1, the days of ``exec_incidents_window_days`` and the hours
    of ``role_quorum_max_hours`` and ``dq_max_hours`` with the nanoseconds of their unit, the
    domain of the same key read through ``demotion_policies_from_values``. Every field defaults
    to the missing key, so ``DemotionPolicy()`` and every record with a missing or invalid value
    refuse at construction, naming the first such field.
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

    These facts are not cut by the counting period of reading 5: each holds while its own
    condition holds. ``cusum_off`` and ``rb4`` are the current levels;
    ``exec_incident_times_ns`` are counted within ``exec_incidents_window_days``, whatever
    demotion lies between; ``role_quorum_lost_since_ns`` and ``dq_failing_since_ns`` are the
    starts of the current conditions, never moved to a later demotion. ``protection_failure``,
    the one fact with no window and no state of its own, says whether a protection failure
    (INV-01 emergency close) is recorded after the start of the counting period of reading 5, a
    reading for the owner: OFF holds while that period lasts. The landing of a fired trigger
    ends it, the LR 8.5 protection row's own landing included where that row moves the version
    (template PAPER: from SHADOW, CONTROLLED_LIVE and FULL_LIVE); a REFUSAL landing does not.
    Where the row moves nothing (the PAPER action at PAPER, OBSERVE and LAB) or does not fire
    (fewer failures than ``protection_failures_max``), OFF holds while the version stays on its
    stage and the desk alerts for an owner act (reading 5). A held action writes no demotion
    entry; only a rise does (reading 6).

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
    counts, hours and days are whole numbers of at least 1 and at most ``(2**63 - 1) // unit``
    (unit 1 for a count, the nanoseconds of an hour or a day otherwise), the domain of the same
    key read through ``demotion_policies_from_values``; an action is a ``RungAction`` or its
    exact text. Every field defaults to the missing key, so ``StageDemotionPolicy()`` and every
    record with a missing or invalid value refuse at construction, naming the first such field.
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

    Every fact covers the counting period of reading 5, a reading for the owner: the rows
    recorded after the version's entry into its current stage by a promotion or by the landing
    of a fired trigger (LR-27), a TRIGGER or CONTINUATION landing that moved the version down
    (reading 6). A held action of either table, a plan 5.9 action that rises while the stage
    stays and a REFUSAL landing leave the period where it is: the first healthy evaluation after
    a refusal episode judges these facts over the period current at the start of the episode.
    The desk composition applies the period (LE13); this table takes the facts as given.

    * ``drawdown_fraction`` is the drawdown of the version's stage book from its peak within the
      period, a ``Decimal`` of at least 0. A drawdown above 1 (a loss beyond the peak equity of
      the book) is accepted and fires: refusing it would block a demotion.
    * ``expectancy_cusum_alarm`` is LE1's alarm on the rows of the period.
    * ``exec_incident_times_ns`` are the times of the execution incidents recorded within the
      period; the table counts those that lie within ``exec_incidents_window_days``.
    * ``protection_failure_count`` is the count of the protection failures on rows recorded
      within the period, never over the version's lifetime.
    * ``aal_below_full_since_ns`` is the start of the current AAL level below AI_FULL, taken from
      the provider states the AAL aggregates (fewer than two families READY, GLOSSARY D-13), never
      from the role quorum (reading 3), and taken no earlier than the start of the period: a level
      that persists after a landing fires again only after another full ``aal_max_hours``, and
      that landing is a CONTINUATION entry when it is caused only by the same onset (reading 6).
    * ``dq_failing_since_ns`` is the start of the current data-quality failure, taken no earlier
      than the start of the period: a failure that persists after a landing fires again only
      after another full ``dq_max_hours``, a CONTINUATION entry when it is caused only by the same
      onset (reading 6).
    * ``real_fills_exist`` says whether real fills recorded within the period exist to compare
      the slippage model with, and ``slip_error`` is the model error over those fills. With real
      fills ``slip_error`` is required (``None`` is refused); without them it must be ``None``
      (an error is refused): PAPER and SHADOW fills are modelled (LR 8.4).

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


def _policy_int(value: object, field: str, minimum: int, *, unit_ns: int) -> int:
    """A policy value: a whole number from ``minimum`` to ``(2**63 - 1) // unit_ns``.

    ``unit_ns`` is the nanoseconds of one unit of the value (``_PER_COUNT`` for a count), so the
    value in nanoseconds fits ``2**63 - 1`` on every entry path, as ``_mapping_count`` bounds it
    before ``int()``. Anything else is SYS.POLICY_INCOMPLETE naming ``field``.
    """
    if type(value) is not int or value < minimum or value > _INT64_MAX // unit_ns:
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
    window_days = _policy_int(
        policy.exec_incidents_window_days, "exec_incidents_window_days", 1, unit_ns=NS_PER_DAY
    )
    incidents_max = _policy_int(
        policy.exec_incidents_max, "exec_incidents_max", 1, unit_ns=_PER_COUNT
    )
    quorum_hours = _policy_int(
        policy.role_quorum_max_hours, "role_quorum_max_hours", 1, unit_ns=NS_PER_HOUR
    )
    dq_hours = _policy_int(policy.dq_max_hours, "dq_max_hours", 1, unit_ns=NS_PER_HOUR)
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
    incidents_max = _policy_int(
        policy.exec_incidents_max, "exec_incidents_max", 1, unit_ns=_PER_COUNT
    )
    window_days = _policy_int(
        policy.exec_incidents_window_days, "exec_incidents_window_days", 1, unit_ns=NS_PER_DAY
    )
    incidents = _policy_action(policy.exec_incidents_action, "exec_incidents_action")
    protection_max = _policy_int(
        policy.protection_failures_max, "protection_failures_max", 1, unit_ns=_PER_COUNT
    )
    protection = _policy_action(policy.protection_failures_action, "protection_failures_action")
    aal_hours = _policy_int(policy.aal_max_hours, "aal_max_hours", 1, unit_ns=NS_PER_HOUR)
    aal = _policy_action(policy.aal_action, "aal_action")
    dq_hours = _policy_int(policy.dq_max_hours, "dq_max_hours", 1, unit_ns=NS_PER_HOUR)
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
        return _policy_int(_mapping_count(value, key, unit_ns), key, 1, unit_ns=unit_ns)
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
    with ``demotion_target(current, PAPER)``, at most once per refusal episode
    (``refusal_episode_landing``). While the refusal persists the desk holds every upward move and
    every re-promotion, keeps OFF and alerts. A landing that moved the version is a REFUSAL
    demotion, which retirement does not count and which leaves the counting period of reading 5
    where it is; one at LAB or RETIRED, or the refused size OFF, writes no entry. Both rules are
    readings for the owner (reading 6).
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

    The action holds while its condition holds, at every evaluation, but it is one demotion
    event only where it rises above the action of the last answered decision (NONE to THROTTLE,
    NONE to OFF, THROTTLE to OFF): the desk writes a TRIGGER ``DemotionEntry`` there
    (``demotion_entry`` with ``size_rose`` True) and none while the action is held or falls. A
    refused decision writes no entry, and the next answered decision rises or not against the
    last answered one: a refusal never removes a TRIGGER entry, and it can add one where an
    LR 8.5 landing at the refused evaluation and the rise at the next answered one follow the
    same condition (the strict side). Both are readings for the owner (reading 6).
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
    LR-47). It lands so at most once per refusal episode (``refusal_episode_landing``): while the
    refusal persists the desk holds every upward move and every re-promotion, keeps OFF and
    alerts, and retirement counts only TRIGGER demotions, never that REFUSAL landing, which the
    desk records only where it moved the version and which leaves the counting period of reading
    5 where it is. A healthy result whose landing lowered the rung writes the entry
    ``demotion_entry`` gives: a TRIGGER entry, or a CONTINUATION entry when only DQ or AAL rows
    continuing an onset that already landed the version alone fired. These rules are readings
    for the owner (readings 5 and 6).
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


def _fired_entry(entry: object, previous: StageTrigger | None) -> tuple[StageTrigger, RungAction]:
    """One fired entry of a ``StageDemotion``: a ``(StageTrigger, RungAction)`` pair whose trigger
    comes strictly after ``previous`` in ``StageTrigger`` order, and a DRAWDOWN_HARD only with
    PAPER (reading 2); anything else is ``VALUE_INVALID`` on ``result``.
    """
    field = "result"
    if type(entry) is not tuple or len(entry) != _PAIR:
        raise DemoteError(DemoteRefusal.VALUE_INVALID, field)
    trigger, action = entry
    if type(trigger) is not StageTrigger or type(action) is not RungAction:
        raise DemoteError(DemoteRefusal.VALUE_INVALID, field)
    if previous is not None and _TRIGGER_POSITION[trigger] <= _TRIGGER_POSITION[previous]:
        raise DemoteError(DemoteRefusal.VALUE_INVALID, field)  # out of order, or repeated
    if trigger is StageTrigger.DRAWDOWN_HARD and action is not RungAction.PAPER:
        raise DemoteError(DemoteRefusal.VALUE_INVALID, field)
    return trigger, action


def _fired_actions(result: object) -> tuple[RungAction, ...]:
    """The distinct fired actions of a ``StageDemotion`` (in ``RungAction`` order), checked.

    Refused with ``VALUE_INVALID`` on ``result``, exactly: another type than ``StageDemotion``;
    a ``fired`` that is not a tuple; an entry that is not a ``(StageTrigger, RungAction)`` pair;
    triggers that are not strictly ascending in ``StageTrigger`` order (a repeated trigger
    included); a DRAWDOWN_HARD with an action other than PAPER, or without DRAWDOWN_SOFT (reading
    2: the hard fraction is at least the soft one, so a hard drawdown always fires the soft row
    too); an ``action`` that is not the strictest fired action. The action of every other row
    comes from the policy, which a result does not carry, so it is not checked here.
    """
    field = "result"
    if type(result) is not StageDemotion:
        raise DemoteError(DemoteRefusal.VALUE_INVALID, field)
    fired: object = result.fired
    if type(fired) is not tuple:
        raise DemoteError(DemoteRefusal.VALUE_INVALID, field)
    triggers: list[StageTrigger] = []
    actions: list[RungAction] = []
    for entry in fired:
        trigger, action = _fired_entry(entry, triggers[-1] if triggers else None)
        triggers.append(trigger)
        actions.append(action)
    if StageTrigger.DRAWDOWN_HARD in triggers and StageTrigger.DRAWDOWN_SOFT not in triggers:
        raise DemoteError(DemoteRefusal.VALUE_INVALID, field)
    if result.action is not strictest_rung(actions):
        raise DemoteError(DemoteRefusal.VALUE_INVALID, field)
    return tuple(action for action in RungAction if action in actions)


def _lowest_landing(current: Stage, targets: Sequence[DemotionTarget]) -> DemotionTarget:
    """The lowest decided stage of ``targets`` from a rung ``current`` (reading 4).

    ``targets`` are the ``demotion_target`` results of the fired actions at ``current``. An
    UNDECIDED_FIRST_LIVE lies at or above ``_UNDECIDED_FLOOR``: a decided stage at or below it
    wins, a decided stage above it leaves the landing undecided. That undecided landing is
    bounded above by the lowest decided stage beside it: the desk resolves it no higher than that
    stage (reading 4, a reading for the owner).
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

    ``current`` is parsed through the closed ``Stage`` set and ``result`` is checked against the
    shape ``stage_demotion`` produces (``_fired_actions`` lists exactly what is checked: the
    type, the pairs, the strict ``StageTrigger`` order, DRAWDOWN_HARD only with PAPER and only
    with DRAWDOWN_SOFT, and ``action`` the strictest fired action); both are checked before
    anything is decided, so a misspelt stage or a malformed result refuses with ``VALUE_INVALID``
    even at RETIRED. RETIRED gives RETIRED_TERMINAL; no fired trigger gives UNCHANGED at
    ``current``. Otherwise ``demotion_target(current, action)`` is applied to each distinct fired
    action and the decided stage with the lowest rung is taken: MOVED when it lies below
    ``current``, UNCHANGED when it does not. An UNDECIDED_FIRST_LIVE never hides a decided PAPER,
    and a decided stage above PAPER never hides an UNDECIDED_FIRST_LIVE; the desk then resolves
    that UNDECIDED_FIRST_LIVE no higher than the lowest decided stage (reading 4).
    ``result.action`` (the register strictness) is not the landing: PAPER is UNCHANGED at OBSERVE
    and PAPER while ONE_RUNG moves them down. On a refusal for ``result`` the desk lands the
    version with ``refused_landing(current)``, the lowest landing of both actions, at most once
    per refusal episode (``refusal_episode_landing``); while the refusal persists it holds every
    upward move and every re-promotion, keeps OFF and alerts, and retirement counts only TRIGGER
    demotions, never that REFUSAL landing (readings for the owner). A healthy landing writes an
    entry only when it moved the version (MOVED or UNDECIDED_FIRST_LIVE): the TRIGGER or
    CONTINUATION entry ``demotion_entry`` gives; an UNCHANGED landing writes none, however often
    its row fires, unless a plan 5.9 action rose there (reading 6). On a refusal for ``current``
    there is no rung to land on, and the desk holds every upward move, stops new entries of the
    version (OFF, the strictest action of plan 5.9) and alerts (reading 6).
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

    The desk lands with it once per refusal episode, at the first evaluation of the episode
    (``refusal_episode_landing``), never at every evaluation: re-applied, it would walk one
    persisting refusal from FULL_LIVE to PAPER, OBSERVE and LAB. While the refusal persists the
    desk holds every upward move and every re-promotion, keeps OFF and alerts. A landing that is
    MOVED is a REFUSAL demotion (one ``DemotionEntry``), which retirement does not count
    (``trigger_demotion_times``); the UNCHANGED landing at LAB and RETIRED_TERMINAL write no
    entry. Both rules are readings for the owner (reading 6).
    """
    here = _stage_of(current, "current")
    return _landing(here, _EVERY_RUNG_ACTION)


def refusal_episode_landing(current: Stage | str, *, first_in_episode: bool) -> DemotionTarget:
    """The landing at one evaluation of a refusal episode (reading 6, a reading for the owner).

    A refusal episode is the run of consecutive evaluations of a version at which its LR 8.5
    answer is refused (a refused ``stage_demotion``, a ``stage_landing`` refused for its
    ``result`` or a refused ``demotion_policies_from_values``); the first evaluation with a
    healthy answer ends it. ``first_in_episode`` is True at the first evaluation of the episode
    and False at every later one, exactly a ``bool``: anything else is refused with
    ``VALUE_INVALID`` on ``first_in_episode``.

    True gives ``refused_landing(current)``. The desk records it as a REFUSAL demotion (one
    ``DemotionEntry``) only when it is MOVED; the UNCHANGED landing at LAB and RETIRED_TERMINAL
    write no REFUSAL entry. False gives UNCHANGED at ``current`` (RETIRED_TERMINAL at RETIRED),
    which writes no REFUSAL entry either: while the refusal persists the desk holds every upward
    move and every re-promotion, keeps OFF for new entries of the version and alerts, but never
    lands the version again. A plan 5.9 action that rose at the same evaluation makes the one
    entry of that evaluation a TRIGGER entry, whatever the landing (reading 6).

    ``current`` is parsed first, through the closed ``Stage`` set, whatever the flag: a stage
    outside it is refused with ``VALUE_INVALID`` on ``current``, and with no rung to land on the
    desk holds every upward move, stops new entries (OFF) and alerts. A refusal for
    ``first_in_episode`` alone is read as a first evaluation: the desk lands with
    ``refused_landing(current)`` (the strict side) and alerts.
    """
    here = _stage_of(current, "current")
    first = _flag(first_in_episode, "first_in_episode")
    return _landing(here, _EVERY_RUNG_ACTION if first else ())


def _landing(here: Stage, actions: Sequence[RungAction]) -> DemotionTarget:
    """The landing at ``here`` of the distinct fired ``actions`` (reading 4)."""
    if here is Stage.RETIRED:
        return DemotionTarget(DemotionOutcome.RETIRED_TERMINAL, None)
    if not actions:
        return DemotionTarget(DemotionOutcome.UNCHANGED, here)
    return _lowest_landing(here, [demotion_target(here, action) for action in actions])


class DemotionCause(StrEnum):
    """Why a version was demoted, the closed set of its demotion history (reading 6).

    One ``DemotionEntry`` is one demotion event, a reading for the owner: an evaluation at which
    a fired trigger lowered the version's rung or size, or the first landing of a refusal episode
    moved it, at most one entry per evaluation.

    * TRIGGER: a fired trigger lowered the rung or the size there. Either a healthy LR 8.5 answer
      whose landing moved the version (MOVED or UNDECIDED_FIRST_LIVE), or a plan 5.9 action that
      rose above the action of the last answered ``demotion_decision`` (NONE to THROTTLE, NONE to
      OFF, THROTTLE to OFF).
    * REFUSAL: the only lowering there is ``refused_landing`` MOVED at the first evaluation of a
      refusal episode.

    A held or falling plan 5.9 action, an UNCHANGED or RETIRED_TERMINAL landing, a later
    evaluation of a refusal episode and a refused ``demotion_decision`` write no entry. Retirement
    counts only the TRIGGER demotions (``trigger_demotion_times``), a reading for the owner.
    """

    TRIGGER = "TRIGGER"
    REFUSAL = "REFUSAL"


def _cause_of(value: object, field: str) -> DemotionCause:
    """``value`` exactly a ``DemotionCause``; its text or anything else is ``VALUE_INVALID``."""
    if type(value) is not DemotionCause:
        raise DemoteError(DemoteRefusal.VALUE_INVALID, field)
    return value


@dataclass(frozen=True, slots=True)
class DemotionEntry:
    """One demotion event of a version: its exchange time ``at_ns`` and its ``cause``.

    A demotion event is one evaluation at which a fired trigger lowered the version's rung or
    size, or the first landing of a refusal episode moved it (reading 6, a reading for the
    owner): ``at_ns`` is the time of that evaluation. The desk writes at most one entry per
    evaluation and none while an action is held, so a condition that persists over many
    evaluations (one execution incident keeping THROTTLE for its 30-day window) is one entry, at
    the evaluation where it first lowered the version. ``DemotionCause`` says which evaluations
    write an entry and with which cause.

    ``at_ns`` is exactly an ``int`` of at least 0 and ``cause`` exactly a ``DemotionCause`` (the
    text ``"TRIGGER"`` is refused): anything else refuses at construction with ``VALUE_INVALID``
    naming the field.
    """

    at_ns: int
    cause: DemotionCause

    def __post_init__(self) -> None:
        _time_ns(self.at_ns, "at_ns")
        _cause_of(self.cause, "cause")


def trigger_demotion_times(entries: tuple[DemotionEntry, ...]) -> tuple[int, ...]:
    """The times of the TRIGGER demotions of a version, in the given order (reading 6).

    ``entries`` is the version's demotion history, a tuple of ``DemotionEntry``, one per demotion
    event: an evaluation at which a fired trigger lowered the version's rung or size, or the
    first landing of a refusal episode moved it, never one per evaluation at which an action is
    held (a reading for the owner, ``DemotionCause``). Every entry is checked again, REFUSAL
    entries included: another container, another record, or a time or a cause changed after
    construction is refused with ``VALUE_INVALID`` on ``entries``. A REFUSAL entry (the landing
    that moved the version at the first evaluation of a refusal episode) is never counted, so a
    refusal never retires a version, a reading for the owner. The times are kept in their given
    order and never sorted, merged or dropped: ``retire_due``, which the desk passes them to,
    refuses times that are unsorted, repeated or after ``now_ns``. On a refusal here the desk
    allows no upward move and no re-promotion while demotions still apply, never retires the
    version or clears its demotion count, and alerts.
    """
    field = "entries"
    if type(entries) is not tuple:
        raise DemoteError(DemoteRefusal.VALUE_INVALID, field)
    times: list[int] = []
    for entry in entries:
        if type(entry) is not DemotionEntry:
            raise DemoteError(DemoteRefusal.VALUE_INVALID, field)
        at_ns = _time_ns(entry.at_ns, field)
        if _cause_of(entry.cause, field) is DemotionCause.TRIGGER:
            times.append(at_ns)
    return tuple(times)


def retire_due(
    demotion_times_ns: Sequence[int],
    now_ns: int,
    max_demotions: int | None,
    window_days: int | None,
) -> bool:
    """True iff at least ``max_demotions`` demotions lie at most ``window_days`` before ``now_ns``.

    ``demotion_times_ns`` is the version's TRIGGER demotion history,
    ``trigger_demotion_times(entries)``: one time per demotion event, an evaluation at which a
    fired trigger lowered the version's rung or size, never one per evaluation at which a held
    action persists, and never a REFUSAL landing (reading 6, readings for the owner). It is
    strictly ascending and not after ``now_ns``; anything else is refused. Both keys are required
    (no default): ``max_demotions`` from 1 to ``2**63 - 1`` and ``window_days`` from 1 to
    ``(2**63 - 1) // NS_PER_DAY``. A time after ``now_ns`` is refused here although the demotion
    tables count it as fired (the clock asymmetry of the module docstring). On a refusal the desk
    allows no upward move and no re-promotion while demotions still apply; it never retires the
    version and never clears its demotion count on a refusal, and it alerts (reading 6).
    """
    limit = _policy_int(max_demotions, "max_demotions", 1, unit_ns=_PER_COUNT)
    window_ns = _policy_int(window_days, "window_days", 1, unit_ns=NS_PER_DAY) * NS_PER_DAY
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

    A version that was never demoted (``None``) has no cooldown. ``last_demotion_ns`` is the time
    of its last ``DemotionEntry``, of either cause, a REFUSAL landing included (reading 6, the
    strict side). ``cooldown_s`` is required, from 0 to ``(2**63 - 1) // NS_PER_SECOND``. The
    cooldown ends exactly ``cooldown_s`` seconds after the demotion (that instant is allowed, one
    nanosecond earlier is not). A demotion after ``now_ns`` is refused, although the demotion
    tables count such a time as fired (the clock asymmetry of the module docstring). On a refusal
    the desk allows no re-promotion (reading 6), never reading the refusal as an allowed
    re-promotion.
    """
    cooldown_ns = _policy_int(cooldown_s, "cooldown_s", 0, unit_ns=NS_PER_SECOND) * NS_PER_SECOND
    now = _time_ns(now_ns, "now_ns")
    if last_demotion_ns is None:
        return True
    last = _time_ns(last_demotion_ns, "last_demotion_ns")
    if last > now:
        raise DemoteError(DemoteRefusal.TIME_IN_FUTURE, "last_demotion_ns")
    return now - last >= cooldown_ns


def evidence_rows_after(demotion_ns: int, row_times_ns: Sequence[int]) -> tuple[int, ...]:
    """The row times recorded strictly after the demotion, in their given order.

    ``demotion_ns`` is the time of the version's last ``DemotionEntry``, of either cause, a REFUSAL
    landing included (reading 6, the strict side). A row recorded at the demotion instant itself
    belongs to the evidence that was demoted. On a refusal the desk takes no row as evidence
    (reading 6).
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
