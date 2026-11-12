"""BT20b: the pure L0 admission of shadow work (LE9).

"May this shadow instance do this kind of shadow work now?" The decidable admission part of the
learning plan's LE9 (Phase 13, BT20), with no engine, no ledger, no table and no writer:

* ``ShadowWork`` is the closed set of shadow work kinds: LIVE_FORWARD (forward shadow work on the
  market stream as it arrives) and TAPE_REPLAY (replay of the recorded tape).
* ``admit_shadow_work(instance, work, governor)`` answers with a ``ShadowAdmission``: a closed
  decision (ADMIT or REFUSE) and a closed reason.

The fixed refusal order:

1. A governor PAUSE (LAG_ABOVE_LIMIT or NOT_MEASURED) refuses EVERY shadow work kind first, with
   the governor's own cause as the reason. LE9: "pauses shadow work when core's loop-lag p99
   exceeds 50 ms". An unmeasured loop lag never runs (``governor_decision`` gives PAUSE for it).
2. TAPE_REPLAY is admitted only for SH_1 (the champion twin) and SH_2 (the challengers). LE9 Must
   NOT, learning plan line 1301: "run tape replay for more than champion and challengers (CPU)";
   BT20 repeats it.
3. LIVE_FORWARD work is admitted for SH_1..SH_5 while the governor RUNs.

Reuse: ``ShadowInstance``, ``GovernorDecision``, ``GovernorReason`` and ``GovernorVerdict`` are
the records of ``trader_domain.shadow_thinning``, imported, never copied. The governor record is
revalidated at this boundary: one forged outside its constructor (a RUN with LAG_ABOVE_LIMIT, or a
raw string in place of a member) is refused, never admitted.

Caps: this module maps NO cap to an instance. Decision C12 (learning plan lines 209-211) makes K
variants per STUDY, and the plan binds neither ``learn.shadow.max_variants`` nor
``learn.shadow.max_studies`` to an instance, so ``shadow_thinning.admit_variants`` and
``shadow_thinning.admit_studies`` stay the separate existing caps, asked by their own callers.

Out of scope:

* The SI21 shadow twins. P12 AMENDMENT 2 (p12 PLAN line 1536) lets the shadow engine serve them,
  but SI21 has its own Core-input-journal replay admission (si-design PLAN, SI21).
* "write paper.db" (LE9 and BT20 Must NOT) is a shell rule of the engine and its writer, not a
  decision of this kernel.
* The settings keys ``learn.shadow.*`` are not registered yet, so no threshold is read here: the
  loop-lag pause threshold stays the explicit argument of ``governor_decision``, whose verdict is
  the input of this function.

Owner documents: .cache/learning-design/PLAN.md LE9 (lines 1272-1301; Instances 1283-1288, the
governor and the caps 1292, Must NOT 1301), the key table (lines 734-736) and C12 (lines 209-211);
.cache/p12-design/PLAN.md BT20 (lines 1280-1291), P12 AMENDMENT 1 (lines 1523-1531) and
AMENDMENT 2 (line 1536).

Pure L0: imports only the standard library and ``trader_domain``; no I/O, no clock, no randomness.
"""

from dataclasses import dataclass
from enum import StrEnum
from typing import Final

from trader_domain.shadow_thinning import (
    GovernorDecision,
    GovernorReason,
    GovernorVerdict,
    ShadowInstance,
)


class ShadowWork(StrEnum):
    """The closed set of shadow work kinds."""

    LIVE_FORWARD = "LIVE_FORWARD"
    """Forward shadow work on the market stream as it arrives (SH_1..SH_5)."""
    TAPE_REPLAY = "TAPE_REPLAY"
    """Replay of the recorded tape (CPU heavy): the champion twin and the challengers only."""


class AdmissionDecision(StrEnum):
    """May the shadow work run now."""

    ADMIT = "ADMIT"
    REFUSE = "REFUSE"


class AdmissionReason(StrEnum):
    """Why the admission decided as it did."""

    ADMITTED = "ADMITTED"
    GOVERNOR_LAG_ABOVE_LIMIT = "GOVERNOR_LAG_ABOVE_LIMIT"
    """The governor paused: core's loop-lag p99 is above the pause threshold."""
    GOVERNOR_NOT_MEASURED = "GOVERNOR_NOT_MEASURED"
    """The governor paused: core's loop-lag p99 is not measured."""
    TAPE_REPLAY_INSTANCE_REFUSED = "TAPE_REPLAY_INSTANCE_REFUSED"
    """Tape replay asked for an instance other than SH_1 and SH_2."""


TAPE_REPLAY_INSTANCES: Final = frozenset({ShadowInstance.SH_1, ShadowInstance.SH_2})
"""LE9 Must NOT: tape replay only for the champion twin (SH_1) and the challengers (SH_2)."""

_PAUSE_REASONS: Final = {
    GovernorReason.LAG_ABOVE_LIMIT: AdmissionReason.GOVERNOR_LAG_ABOVE_LIMIT,
    GovernorReason.NOT_MEASURED: AdmissionReason.GOVERNOR_NOT_MEASURED,
}
"""The admission reason of each governor PAUSE cause."""

_ADMISSION_REASONS: Final = {
    AdmissionDecision.ADMIT: frozenset({AdmissionReason.ADMITTED}),
    AdmissionDecision.REFUSE: frozenset(
        {
            AdmissionReason.GOVERNOR_LAG_ABOVE_LIMIT,
            AdmissionReason.GOVERNOR_NOT_MEASURED,
            AdmissionReason.TAPE_REPLAY_INSTANCE_REFUSED,
        }
    ),
}
"""The only reasons each admission decision may carry."""


@dataclass(frozen=True, slots=True)
class ShadowAdmission:
    """The answer of ``admit_shadow_work``: a closed decision and its reason.

    ``decision`` and ``reason`` are the exact enum members: a raw string such as ``"ADMIT"``
    compares equal to its member but is refused, never coerced. ADMIT carries only ADMITTED;
    REFUSE carries only a governor cause or the tape-replay instance refusal.
    """

    decision: AdmissionDecision
    reason: AdmissionReason

    def __post_init__(self) -> None:
        if type(self.decision) is not AdmissionDecision:
            raise ValueError("decision must be an AdmissionDecision")
        if type(self.reason) is not AdmissionReason:
            raise ValueError("reason must be an AdmissionReason")
        allowed = _ADMISSION_REASONS.get(self.decision)
        if allowed is None or self.reason not in allowed:
            raise ValueError("an admission reason does not belong to its decision")


def admit_shadow_work(
    instance: ShadowInstance, work: ShadowWork, governor: GovernorVerdict
) -> ShadowAdmission:
    """ADMIT or REFUSE one kind of shadow work for one shadow instance, in the fixed order.

    A governor PAUSE refuses every work kind first; then tape replay is refused outside SH_1 and
    SH_2; everything else is admitted while the governor RUNs. Each argument must be its exact
    type, and the governor record is revalidated here, so a forged verdict is refused.
    """
    if type(instance) is not ShadowInstance:
        raise ValueError("instance must be a ShadowInstance")
    if type(work) is not ShadowWork:
        raise ValueError("work must be a ShadowWork")
    if type(governor) is not GovernorVerdict:
        raise ValueError("governor must be a GovernorVerdict")
    # Revalidate the verdict, including one forged outside its constructor.
    GovernorVerdict.__post_init__(governor)
    # 1. A governor PAUSE refuses every work kind first; an unmeasured lag never runs.
    if governor.decision is GovernorDecision.PAUSE:
        return ShadowAdmission(AdmissionDecision.REFUSE, _PAUSE_REASONS[governor.reason])
    # 2. Tape replay only for the champion twin and the challengers (CPU).
    if work is ShadowWork.TAPE_REPLAY and instance not in TAPE_REPLAY_INSTANCES:
        return ShadowAdmission(
            AdmissionDecision.REFUSE, AdmissionReason.TAPE_REPLAY_INSTANCE_REFUSED
        )
    # 3. The governor RUNs: live-forward work for SH_1..SH_5, tape replay for SH_1 and SH_2.
    return ShadowAdmission(AdmissionDecision.ADMIT, AdmissionReason.ADMITTED)
