"""The states of a program release (L0).

Owner document: the router deployment plan (.cache/p17-design/PLAN.md), section 4.2
    ("release_model.py: the activation state machine (INSTALLED, ACTIVATING, HEALTH_WAIT, ACTIVE,
    ROLLED_BACK, STUCK_SAFE) and the gates G1-G8", task FN31), and the self-improvement and
    safe-box plan (.cache/si-design/PLAN.md), task SI11 ("release_model.py additions: CANDIDATE,
    JUDGED, SHADOW, WAITING_LIVE, STAGED, CANARY, WATCH, PROBATION and LKG; ROLLED_BACK,
    SUPERSEDED and STUCK_SAFE are kept"), with 4.10 F10, 4.12, 4.13 and 4.16.
Filled in: the self-improvement pipeline, task SI11 (after SI0; worktree-eligible), which
    creates this module because task FN31 has not landed yet. FN31 adds its activation states
    (INSTALLED, ACTIVATING, HEALTH_WAIT, ACTIVE) and the gates G1-G8 to this module; task SI22
    adds the transitions ("the release_model states").

What is fixed here: the names of the states a release passes through in the self-improvement
pipeline, and the states whose window keeps CIJ days alive (4.12 retention: no open SHADOW,
CANARY, WATCH or PROBATION window covers a day that is dropped). No transition is fixed here.
"""

from enum import StrEnum
from typing import Final


class ReleaseState(StrEnum):
    """Where a release stands. Pinned and append-only."""

    CANDIDATE = "CANDIDATE"
    """Built from a job and being judged (J1-J4, review)."""
    JUDGED = "JUDGED"
    """The judge and the review passed (4.10 F6, F7)."""
    SHADOW = "SHADOW"
    """In the shadow window (4.12)."""
    WAITING_LIVE = "WAITING_LIVE"
    """A CORE candidate after SHADOW PASS, before the first GO LIVE (4.10 F10, CA-07)."""
    STAGED = "STAGED"
    """Certified, held while HALT, a HUMAN-only stop or a freeze is active, or while the canary
    venue is latched or stopped (4.13, 4.16 ADV-06)."""
    CANARY = "CANARY"
    """Active under G16 on the evidence venue (4.13, CORE only)."""
    WATCH = "WATCH"
    """Active in its watch window (4.13: CORE 7 days, CORE_PROCESS 48 h, SERVICE and LIGHT 24 h)."""
    PROBATION = "PROBATION"
    """CORE after its watch: 14 days or the pre-registered n (4.13)."""
    LKG = "LKG"
    """The last known good release (kept by the prune: "keep 10 plus LKG")."""
    ROLLED_BACK = "ROLLED_BACK"
    """Replaced by its parent after a trigger or his tap (4.13)."""
    SUPERSEDED = "SUPERSEDED"
    """Replaced by a later release before it became LKG (kept from the release model)."""
    STUCK_SAFE = "STUCK_SAFE"
    """A rollback across a schema the parent does not support: no entries, protection on,
    urgent e-mail (P17 FN31; 4.13)."""


SI_STATES: Final = frozenset(
    {
        ReleaseState.CANDIDATE,
        ReleaseState.JUDGED,
        ReleaseState.SHADOW,
        ReleaseState.WAITING_LIVE,
        ReleaseState.STAGED,
        ReleaseState.CANARY,
        ReleaseState.WATCH,
        ReleaseState.PROBATION,
        ReleaseState.LKG,
    }
)
"""The states task SI11 adds."""
KEPT_STATES: Final = frozenset(
    {ReleaseState.ROLLED_BACK, ReleaseState.SUPERSEDED, ReleaseState.STUCK_SAFE}
)
"""The states SI11 keeps from the release model."""
WINDOW_STATES: Final = frozenset(
    {ReleaseState.SHADOW, ReleaseState.CANARY, ReleaseState.WATCH, ReleaseState.PROBATION}
)
"""4.12 retention: a CIJ day covered by an open window of one of these states is never
dropped."""
