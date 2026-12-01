"""Make-before-break rotation of a connection: the order of the steps and the schedule (pure).

"How does a connection that the exchange will cut after 24 hours get replaced without a gap?"
Before the cut, at ``stream.rotate_after_h`` (23 hours), the link opens a REPLACEMENT connection to
the same host and route, subscribes it to the same streams, and waits until the replacement has
delivered a frame of its canary stream. Only then are the order books built on the new connection
(a new generation) allowed to take over, and only after that is the old connection closed. During
the overlap both connections feed the store; duplicates are harmless (marks overwrite, book tops
dedupe by update id, depth by ``u <= last_u``). A rotation is not a reconnect: it is not counted in
the reconnect storm rule and does not touch the backoff.

Owner document: research/binance.md BX-CFG-09 (rotation at 23 of the 24 hours the exchange allows)
    and BX-STR-02; MARKET_INTELLIGENCE.md section 11 (MD-03: a planned rotation is not counted);
    master-prompt.md M§66; the Phase 3 design of 2026-10-10 (task T11).
Filled in: Phase 3 (AR-P-03), READ SIDE ONLY.

This module holds the two pure parts: ``RotationCycle`` is the state machine of ONE rotation and
REFUSES a step taken out of order (``retire_old`` before the replacement has delivered a canary
frame raises), so the rule "never close the old connection before the new one delivers" lives in a
type and not in the discipline of the caller; ``RotationSchedule`` says when a link may try again
after a rotation that was abandoned. The shell that opens the connections is the supervisor.

UNVERIFIED live: a rotation needs 23 hours of a running connection (the 24 hour cut itself was never
observed, plan Appendix D); the tests drive it with a manual clock.
"""

from dataclasses import dataclass
from enum import StrEnum
from typing import Final

from trader_domain.clock import NS_PER_S

ROTATION_RETRY_NS: Final = 300 * NS_PER_S
"""Engineering bound, no document id: after a rotation was abandoned the link waits this long
before it tries again (the old connection keeps serving; the exchange cut is hours away)."""

ROTATION_DEADLINE_NS: Final = 120 * NS_PER_S
"""Engineering bound, no document id: a rotation that has not switched within this long is
abandoned (open 10 s, subscribe a few seconds, first canary frame within 10 s, books up to 30 s)."""


class RotationStage(StrEnum):
    """Where a rotation is. The stages follow each other in this order."""

    OPENING = "OPENING"
    """The replacement connection is being opened and subscribed."""
    VERIFYING = "VERIFYING"
    """The replacement is LIVE; it has not delivered a canary frame yet."""
    HANDOVER = "HANDOVER"
    """The replacement delivers; the books of the new generation are being built."""
    RETIRING = "RETIRING"
    """The new generation is ready and is now the active one; the old connection may be closed."""
    DONE = "DONE"
    ABANDONED = "ABANDONED"


class AbandonReason(StrEnum):
    """Why a rotation was given up (the old connection keeps serving)."""

    CONNECT_FAILED = "CONNECT_FAILED"
    REPLACEMENT_FAILED = "REPLACEMENT_FAILED"
    NO_CANARY = "NO_CANARY"
    HANDOVER_FAILED = "HANDOVER_FAILED"
    OLD_LINK_LOST = "OLD_LINK_LOST"
    NO_ATTEMPT_SLOT = "NO_ATTEMPT_SLOT"
    DEADLINE = "DEADLINE"
    PLAN_CHANGED = "PLAN_CHANGED"
    STOPPED = "STOPPED"


class RotationOrderError(RuntimeError):
    """A step of a rotation was taken out of order (a bug of the caller, never swallowed)."""


_ORDER: Final = (
    RotationStage.OPENING,
    RotationStage.VERIFYING,
    RotationStage.HANDOVER,
    RotationStage.RETIRING,
    RotationStage.DONE,
)


class RotationCycle:
    """The steps of ONE rotation, in order; a step out of order raises ``RotationOrderError``.

    ``replacement_live`` (LIST_SUBSCRIPTIONS echoed the streams) -> ``canary_delivered`` (the first
    canary frame arrived on the replacement) -> ``handover_ready`` (the books of the new generation
    are ready, the new generation is the active one) -> ``old_retired`` (the old connection was
    closed). ``abandon`` ends a rotation from any stage before DONE.
    """

    def __init__(self, started_mono_ns: int) -> None:
        """Start a rotation (stage OPENING) at ``started_mono_ns``."""
        self._stage = RotationStage.OPENING
        self._started_ns = started_mono_ns
        self._reason: AbandonReason | None = None

    @property
    def stage(self) -> RotationStage:
        """Where the rotation is."""
        return self._stage

    @property
    def started_mono_ns(self) -> int:
        """When the rotation started."""
        return self._started_ns

    @property
    def abandon_reason(self) -> AbandonReason | None:
        """Why the rotation was given up, or None."""
        return self._reason

    @property
    def finished(self) -> bool:
        """True after DONE or ABANDONED."""
        return self._stage in (RotationStage.DONE, RotationStage.ABANDONED)

    @property
    def may_retire_old(self) -> bool:
        """True only when the replacement has delivered and the new generation is ready."""
        return self._stage is RotationStage.RETIRING

    def expired(self, now_mono_ns: int) -> bool:
        """True when the rotation is unfinished and older than ``ROTATION_DEADLINE_NS``."""
        return not self.finished and now_mono_ns - self._started_ns > ROTATION_DEADLINE_NS

    def _advance(self, expected: RotationStage) -> None:
        if self._stage is not expected:
            raise RotationOrderError(
                f"step for {expected.value} taken in stage {self._stage.value}"
            )
        self._stage = _ORDER[_ORDER.index(expected) + 1]

    def replacement_live(self) -> None:
        """The replacement connection is LIVE: OPENING becomes VERIFYING."""
        self._advance(RotationStage.OPENING)

    def canary_delivered(self) -> None:
        """The replacement delivered its first canary frame: VERIFYING becomes HANDOVER."""
        self._advance(RotationStage.VERIFYING)

    def handover_ready(self) -> None:
        """The new generation is ready and active: HANDOVER becomes RETIRING."""
        self._advance(RotationStage.HANDOVER)

    def old_retired(self) -> None:
        """The old connection was closed: RETIRING becomes DONE."""
        self._advance(RotationStage.RETIRING)

    def abandon(self, reason: AbandonReason) -> None:
        """Give the rotation up (idempotent once finished; DONE cannot be abandoned)."""
        if self._stage is RotationStage.DONE:
            raise RotationOrderError("a finished rotation cannot be abandoned")
        if self._stage is not RotationStage.ABANDONED:
            self._stage = RotationStage.ABANDONED
            self._reason = reason


@dataclass(slots=True)
class RotationCounters:
    """What the rotations of a link did, as plain counts."""

    started: int = 0
    switched: int = 0
    abandoned: int = 0


class RotationSchedule:
    """When a link may start a rotation: not while one runs, not soon after an abandoned one.

    Not thread safe: one owner. ``finished`` takes the cycle that ended; after an abandoned one the
    link waits ``ROTATION_RETRY_NS`` before the next try.
    """

    def __init__(self) -> None:
        """Create a schedule that allows a rotation at once."""
        self._not_before_ns = 0
        self._active: RotationCycle | None = None
        self.counters = RotationCounters()

    @property
    def active(self) -> RotationCycle | None:
        """The rotation in progress, or None."""
        return self._active

    def may_start(self, now_mono_ns: int) -> bool:
        """True when no rotation runs and the retry wait after an abandoned one is over."""
        return self._active is None and now_mono_ns >= self._not_before_ns

    def start(self, now_mono_ns: int) -> RotationCycle:
        """Begin a rotation.

        Raises:
            RotationOrderError: one is running already, or the retry wait is not over.
        """
        if not self.may_start(now_mono_ns):
            raise RotationOrderError("a rotation may not start now")
        self._active = RotationCycle(now_mono_ns)
        self.counters.started += 1
        return self._active

    def finished(self, cycle: RotationCycle, now_mono_ns: int, retry_after_ns: int = 0) -> None:
        """The rotation ended: count it, and after an abandoned one set the retry wait.

        The wait is ``ROTATION_RETRY_NS`` or ``retry_after_ns`` when that is longer: the wait that
        the failure of the replacement asked for (a 429 or a 418 with its ``Retry-After``; hardening
        finding H3-F1: a fixed 300 s sent an upgrade every 5 minutes into a two-hour ban).
        """
        if cycle is not self._active or not cycle.finished:
            raise RotationOrderError("only the active, finished rotation can be recorded")
        if retry_after_ns < 0:
            raise ValueError("a retry wait is never negative")
        if cycle.stage is RotationStage.DONE:
            self.counters.switched += 1
        else:
            self.counters.abandoned += 1
            self._not_before_ns = now_mono_ns + max(ROTATION_RETRY_NS, retry_after_ns)
        self._active = None
