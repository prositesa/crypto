"""The venue state machine of the multi-venue build (L0): which state a venue is in, which event
moves it, who may cause each move, and when new entries may open there.

"May the program open a new position on this exchange now, and who may move the exchange out of
the state it is in?" One machine serves every venue (plan conflict C11: three design reports gave
three machines). Core is its only writer (the venue supervisor of tasks MV21 and MV22 feeds it the
events); the card the user sees is a pure projection of it (``venue_status``).

Owner document: the multi-venue plan of 2026-10-16 (.cache/mv-design/PLAN.md section 4.6 "Keys,
    intake, venue state, authorization and licence", section 4.4 (the trip table: who resumes),
    conflicts C11, C12 and C26, task MV3), with its MV ADDENDUM (SAFE BOX) of 2026-10-16 (his
    switch is the safe box's durable ``venue_switch`` record; a first connect sets it STARTED) and
    the safe-box plan's permission states (.cache/si-design/PLAN.md 4.5 G2: an UNKNOWN venue clears
    by itself, a withdrawal permission is HUMAN-only).
Filled in: multi-venue task MV3.

The states are the plan's (4.6), the very names the risk inputs already carry
(``risk_inputs.VenueStateName``, task MV1): ``VenueState`` IS that enum, so the risk engine's
activation gate and this machine can never disagree on a name. The main path is CODE_LOCKED (no
venue licence yet) -> NOT_CONNECTED -> KEY_PENDING -> CHECKING -> READY -> DRILL -> ACTIVE. The
side states: PAUSED (his switch is OFF), ENTRY_BLOCKED (an automatic gate or latch), UNKNOWN (reads
failing: the venue counts 0 equity, its protection stays on), BLOCKED_MODE (the account is in a
mode the program does not trade), BLOCKED_PERMISSION (the key has a permission it must not have or
lacks one it needs), KEY_INVALID (the venue rejects the key), HALTED (a HUMAN-only stop of that
venue) and DISCONNECTED (he removed the key with ``venue.disconnect``). KEY_EXPIRING is a flag with
a countdown (the card's notice), never a state.

Every transition is one row of ``TRANSITIONS`` and names who may cause it (``Actor``), separately
for a venue that has never been ACTIVE and for one that has (``been_active``: a ``vau_`` was minted
for its current account and signing algorithm). The rules the rows keep:

* HUMAN-only exits (plan MV3): nothing but his act leaves HALTED or BLOCKED_PERMISSION, nor
  BLOCKED_MODE once the venue has been ACTIVE; before that, BLOCKED_MODE clears by itself when his
  fix passes the check. SYSTEM may only move such a venue to another state that only he can leave
  (a stop never weakens): BLOCKED_PERMISSION or BLOCKED_MODE to HALTED, BLOCKED_MODE to
  BLOCKED_PERMISSION. (A recorded reading of the plan's "HUMAN-only exits", for the lead: without
  it, a HALT trip on a venue whose key is blocked would escape the review its HALTED asks for. The
  card keeps the key's finding as a notice: ``venue_status.NOTICE_REASONS``.)
* His switch (readme row "Per-exchange trading switches": he can switch any exchange on or off at
  any time, and stopping never waits for anything): ``SWITCHED_OFF`` and ``SWITCHED_ON`` are HIS
  acts, and both are accepted in EVERY state. They move only the three operating states (ACTIVE,
  PAUSED, ENTRY_BLOCKED); in every other state the switch is recorded by the safe box (its durable
  ``venue_switch``) and the state stays as it is, as it does when he starts a venue that is
  already started or stops one that is already stopped. The one refusal: his START of a PAUSED
  venue that has not been ACTIVE under its current account (the rule below).
* Where a venue lands when it (re)enters operation is decided by the facts, never by the path
  (``operating_state``): PAUSED while his switch is OFF (only his START leaves it), else
  ENTRY_BLOCKED while a latch or trip of the venue stands (only its clearing leaves it), else
  ACTIVE. So no path of the program's own events, through any side state and back, turns a venue
  he stopped, or one whose latch stands, into ACTIVE (plan 4.4: "his per-venue switch OFF ...
  resume HUMAN"), the state the risk engine's LIVE activation gate requires. The drill opens an
  entry, so it does not start while his switch is OFF or a venue latch stands.
* A venue that has never been ACTIVE reaches ACTIVE only through its drill (``DRILL_PASSED``: the
  ``vau_`` is minted after A9). Every other way into ACTIVE (``REACTIVATED``, ``CLEARED`` of an
  entry latch, his ``SWITCHED_ON`` of a PAUSED venue) is refused while ``been_active`` is false.
* Every way back from UNKNOWN, KEY_INVALID, BLOCKED_MODE, BLOCKED_PERMISSION and HALTED passes
  READY, and READY moves on only by SYSTEM (``REACTIVATED``, once ``been_active``: the renewal
  rule of 4.6 re-mints the ``vau_`` without a new drill) or through the drill. PAUSED and
  ENTRY_BLOCKED return to operation directly (his START, the latch's clearing), once
  ``been_active``.
* A first-connect check that fails saves nothing (readme row "Connecting or renewing a key runs a
  full check first"): CHECKING returns to NOT_CONNECTED, and the wizard lists every problem. A
  renewal of a working key runs beside the machine and changes no state unless it fixes one
  (``CLEARED``).
* The switch itself is the safe box's record, so ``entries_allowed`` and the card read it directly
  as well: a state that disagrees with the switch can only refuse.

``entries_allowed`` answers the plan's rule: new entries may open on a venue iff it is ACTIVE, his
switch is ON, the global ``lva_`` exists, the venue's ``vau_`` is bound to it (the risk engine's own
test, ``VenueAuthorization.bound_to``), no venue latch stands, and no aggregate or global stop
stands. Risk-reducing actions never ask it (INV-20).

No I/O, no clock, no configuration value.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import Final, Self

from pydantic import BaseModel, ConfigDict, StrictBool, model_validator

from trader_domain.risk_inputs import LiveAuthorization, VenueAuthorization, VenueStateName
from trader_domain.venues import VenueId

__all__ = [
    "ACTIVE_ENTRANCES",
    "KEYED_STATES",
    "TRANSITIONS",
    "Actor",
    "Transition",
    "VenueFacts",
    "VenueState",
    "VenueStateEvent",
    "VenueTransitionError",
    "allowed_actors",
    "entries_allowed",
    "human_held",
    "next_state",
    "operating_state",
]

VenueState = VenueStateName
"""The state of one venue (plan 4.6): the enum of the risk inputs itself (module docstring)."""


class Actor(StrEnum):
    """Who causes a transition: HUMAN is his own act (on the safe-box page or the root shell);
    SYSTEM is the program."""

    HUMAN = "HUMAN"
    SYSTEM = "SYSTEM"


class VenueStateEvent(StrEnum):
    """What moves a venue from one state to another (the "VenueEvent kinds" of task MV3; the name
    ``VenueEvent`` itself belongs to the announcements model of task MV13). Appended only.

    LICENSED: the venue licence exists (the live lock and that venue's verifier row, plan 4.6).
    KEY_BEGUN: he starts connecting a key. KEY_ABANDONED: he cancels the intake, or it expires.
    KEY_SUBMITTED: he hands the key back for the check. CHECK_PASSED, CHECK_FAILED: the full
    first-connect check passed (the key is stored), or failed (nothing is stored). DRILL_STARTED,
    DRILL_PASSED, DRILL_FAILED: the automatic minimum drill began, passed (the ``vau_`` is minted),
    or failed with a transient cause (the one automatic retry starts from READY; any other failure
    is a ``HALT``). REACTIVATED: the venue's ``vau_`` is valid again without a new drill (same
    account and algorithm). SWITCHED_OFF, SWITCHED_ON: his switch (STOP and START; accepted in
    every state). LATCHED: an automatic entry gate or latch engaged. READS_FAILED: the venue's
    reads fail. KEY_REJECTED: the venue rejects the key. MODE_REFUSED: the account is in a mode
    the program does not trade, or the one-time mode setup
    failed. PERMISSION_REFUSED: the key's permissions fail the check. HALT: a HUMAN-only stop of the
    venue. CLEARED: the condition of a side state is gone (the target and who may clear it depend
    on the state). DISCONNECT: he removes the key.
    """

    LICENSED = "LICENSED"
    KEY_BEGUN = "KEY_BEGUN"
    KEY_ABANDONED = "KEY_ABANDONED"
    KEY_SUBMITTED = "KEY_SUBMITTED"
    CHECK_PASSED = "CHECK_PASSED"
    CHECK_FAILED = "CHECK_FAILED"
    DRILL_STARTED = "DRILL_STARTED"
    DRILL_PASSED = "DRILL_PASSED"
    DRILL_FAILED = "DRILL_FAILED"
    REACTIVATED = "REACTIVATED"
    SWITCHED_OFF = "SWITCHED_OFF"
    SWITCHED_ON = "SWITCHED_ON"
    LATCHED = "LATCHED"
    READS_FAILED = "READS_FAILED"
    KEY_REJECTED = "KEY_REJECTED"
    MODE_REFUSED = "MODE_REFUSED"
    PERMISSION_REFUSED = "PERMISSION_REFUSED"
    HALT = "HALT"
    CLEARED = "CLEARED"
    DISCONNECT = "DISCONNECT"


class VenueTransitionError(ValueError):
    """The event does not move a venue in that state, that actor may not cause it, or the drill
    waits for his switch and the venue's latches."""


@dataclass(frozen=True, slots=True)
class Transition:
    """One row of the machine: ``event`` moves ``source`` to ``target``. ``before`` are the actors
    who may cause it while the venue has never been ACTIVE, ``after`` once it has (an empty set:
    nobody, the move is refused). A row whose target is an operating state other than its source
    lands where ``operating_state`` says (its target is what the event means when the facts
    agree); a row whose target is its source records the event and leaves the state."""

    source: VenueStateName
    event: VenueStateEvent
    target: VenueStateName
    before: frozenset[Actor]
    after: frozenset[Actor]

    def actors(self, *, been_active: bool) -> frozenset[Actor]:
        """Who may cause this move for a venue that has (or has never) been ACTIVE."""
        return self.after if been_active else self.before


_S: Final = VenueStateName
_E: Final = VenueStateEvent
_HUMAN: Final = frozenset({Actor.HUMAN})
_SYSTEM: Final = frozenset({Actor.SYSTEM})
_BOTH: Final = frozenset(Actor)
_NOBODY: Final[frozenset[Actor]] = frozenset()

KEYED_STATES: Final[tuple[VenueStateName, ...]] = (
    _S.READY,
    _S.DRILL,
    _S.ACTIVE,
    _S.PAUSED,
    _S.ENTRY_BLOCKED,
    _S.UNKNOWN,
    _S.BLOCKED_MODE,
    _S.BLOCKED_PERMISSION,
    _S.KEY_INVALID,
    _S.HALTED,
)
"""The states in which a key of the venue is stored (the first-connect check passed)."""
_OPERATING: Final = frozenset({_S.ACTIVE, _S.PAUSED, _S.ENTRY_BLOCKED})
_WORKING: Final = (_S.READY, _S.ACTIVE, _S.PAUSED, _S.ENTRY_BLOCKED)
_SIGNING: Final = (*_WORKING, _S.DRILL)


def _rows(
    event: VenueStateEvent,
    sources: Iterable[VenueStateName],
    target: VenueStateName,
    before: frozenset[Actor],
    after: frozenset[Actor] | None = None,
) -> list[Transition]:
    return [
        Transition(source, event, target, before, before if after is None else after)
        for source in sources
    ]


def _stays(
    event: VenueStateEvent, sources: Iterable[VenueStateName], actors: frozenset[Actor]
) -> list[Transition]:
    return [Transition(source, event, source, actors, actors) for source in sources]


def _table(
    rows: Iterable[Transition],
) -> Mapping[tuple[VenueStateName, VenueStateEvent], Transition]:
    table: dict[tuple[VenueStateName, VenueStateEvent], Transition] = {}
    for row in rows:
        if (row.source, row.event) in table:
            raise AssertionError("one transition per state and event")
        table[row.source, row.event] = row
    return MappingProxyType(table)


TRANSITIONS: Final = _table(
    [
        # the main path (plan 4.6)
        *_rows(_E.LICENSED, (_S.CODE_LOCKED,), _S.NOT_CONNECTED, _SYSTEM),
        *_rows(_E.KEY_BEGUN, (_S.NOT_CONNECTED, _S.DISCONNECTED), _S.KEY_PENDING, _HUMAN),
        *_rows(_E.KEY_ABANDONED, (_S.KEY_PENDING,), _S.NOT_CONNECTED, _BOTH),
        *_rows(_E.KEY_SUBMITTED, (_S.KEY_PENDING,), _S.CHECKING, _HUMAN),
        *_rows(_E.CHECK_FAILED, (_S.CHECKING,), _S.NOT_CONNECTED, _SYSTEM),
        *_rows(_E.CHECK_PASSED, (_S.CHECKING,), _S.READY, _SYSTEM),
        *_rows(_E.DRILL_STARTED, (_S.READY,), _S.DRILL, _SYSTEM),
        *_rows(_E.DRILL_PASSED, (_S.DRILL,), _S.ACTIVE, _SYSTEM),
        *_rows(_E.DRILL_FAILED, (_S.DRILL,), _S.READY, _SYSTEM),
        # back to operation: only for a venue that has been ACTIVE (its vau_ re-minted or still
        # valid); each lands where operating_state says (his switch, then the venue's latches)
        *_rows(_E.REACTIVATED, (_S.READY,), _S.ACTIVE, _NOBODY, _SYSTEM),
        *_rows(_E.SWITCHED_ON, (_S.PAUSED,), _S.ACTIVE, _NOBODY, _HUMAN),
        *_rows(_E.CLEARED, (_S.ENTRY_BLOCKED,), _S.ACTIVE, _NOBODY, _BOTH),
        # his switch, accepted in every state (it moves only an operating state), and the gates
        *_rows(_E.SWITCHED_OFF, (_S.ACTIVE, _S.ENTRY_BLOCKED), _S.PAUSED, _HUMAN),
        *_stays(
            _E.SWITCHED_OFF,
            (state for state in _S if state not in {_S.ACTIVE, _S.ENTRY_BLOCKED}),
            _HUMAN,
        ),
        *_stays(_E.SWITCHED_ON, (state for state in _S if state is not _S.PAUSED), _HUMAN),
        *_rows(_E.LATCHED, (_S.ACTIVE,), _S.ENTRY_BLOCKED, _SYSTEM),
        *_rows(_E.READS_FAILED, _WORKING, _S.UNKNOWN, _SYSTEM),
        # the side states, entered by SYSTEM (a HALT by him too); a stop never moves to a weaker one
        *_rows(_E.KEY_REJECTED, (*_SIGNING, _S.UNKNOWN), _S.KEY_INVALID, _SYSTEM),
        *_rows(_E.MODE_REFUSED, _SIGNING, _S.BLOCKED_MODE, _SYSTEM),
        *_rows(
            _E.PERMISSION_REFUSED,
            (*_SIGNING, _S.UNKNOWN, _S.BLOCKED_MODE),
            _S.BLOCKED_PERMISSION,
            _SYSTEM,
        ),
        *_rows(
            _E.HALT, (state for state in KEYED_STATES if state is not _S.HALTED), _S.HALTED, _BOTH
        ),
        # leaving UNKNOWN, KEY_INVALID, BLOCKED_MODE, BLOCKED_PERMISSION or HALTED: back to READY
        *_rows(_E.CLEARED, (_S.UNKNOWN,), _S.READY, _SYSTEM),
        *_rows(_E.CLEARED, (_S.KEY_INVALID,), _S.READY, _BOTH),
        *_rows(_E.CLEARED, (_S.BLOCKED_MODE,), _S.READY, _BOTH, _HUMAN),
        *_rows(_E.CLEARED, (_S.BLOCKED_PERMISSION, _S.HALTED), _S.READY, _HUMAN),
        # he removes the key (the verb itself requires a flat venue; the drill ends first)
        *_rows(
            _E.DISCONNECT,
            (state for state in KEYED_STATES if state is not _S.DRILL),
            _S.DISCONNECTED,
            _HUMAN,
        ),
    ]
)
"""Every transition of the machine, keyed by (state, event). A pair that is not here is refused."""

ACTIVE_ENTRANCES: Final[frozenset[VenueStateEvent]] = frozenset(
    row.event
    for row in TRANSITIONS.values()
    if row.target is _S.ACTIVE and row.source is not _S.ACTIVE
)
"""The events that can make a venue ACTIVE (when the facts let it land there)."""


def operating_state(*, switch_on: bool, venue_latched: bool) -> VenueStateName:
    """Where a venue lands when it (re)enters operation: PAUSED while his switch is OFF (only his
    START leaves it), else ENTRY_BLOCKED while a latch or trip of the venue stands, else ACTIVE.

    Raises:
        TypeError: a flag is not a bool.
    """
    switch, latched = _flag(switch_on, "switch_on"), _flag(venue_latched, "venue_latched")
    if not switch:
        return _S.PAUSED
    return _S.ENTRY_BLOCKED if latched else _S.ACTIVE


def allowed_actors(
    state: VenueStateName, event: VenueStateEvent, *, been_active: bool
) -> frozenset[Actor]:
    """Who may cause ``event`` on a venue in ``state``; empty when nobody may (no such move).
    ``next_state`` still refuses a drill that would start while his switch is OFF or a venue
    latch stands, and an event the facts contradict."""
    row = TRANSITIONS.get((_state(state), _event(event)))
    return _NOBODY if row is None else row.actors(been_active=_flag(been_active, "been_active"))


def next_state(
    state: VenueStateName,
    event: VenueStateEvent,
    actor: Actor,
    *,
    been_active: bool,
    switch_on: bool,
    venue_latched: bool,
) -> VenueStateName:
    """The state ``event``, caused by ``actor``, moves a venue in ``state`` to.

    ``been_active`` is true once the venue has been ACTIVE under its current account and signing
    algorithm (a ``vau_`` was minted for them); a change of either makes it false again (plan 4.6:
    a new drill). ``switch_on`` (his switch: the safe box's ``venue_switch`` STARTED) and
    ``venue_latched`` (a latch or trip of this venue) are the facts once the event has happened;
    a move into the operating states lands where ``operating_state`` says.

    Raises:
        TypeError: an argument is not of its type.
        ValueError: the facts contradict the event (his STOP with the switch ON, his START with it
            OFF, a latch that engaged with no latch standing).
        VenueTransitionError: ``event`` does not move a venue in ``state``, ``actor`` may not
            cause it, or the drill would start while his switch is OFF or a venue latch stands.
    """
    if not isinstance(actor, Actor):
        raise TypeError("not an actor")
    checked_state, checked_event = _state(state), _event(event)
    active_before = _flag(been_active, "been_active")
    switch, latched = _flag(switch_on, "switch_on"), _flag(venue_latched, "venue_latched")
    if (
        (checked_event is _E.SWITCHED_OFF and switch)
        or (checked_event is _E.SWITCHED_ON and not switch)
        or (checked_event is _E.LATCHED and not latched)
    ):
        raise ValueError(f"the facts contradict {checked_event.value}")
    row = TRANSITIONS.get((checked_state, checked_event))
    if row is None:
        raise VenueTransitionError(
            f"{checked_event.value} does not move a venue that is {checked_state.value}"
        )
    if actor not in row.actors(been_active=active_before):
        raise VenueTransitionError(
            f"{actor.value} may not cause {checked_event.value} on a venue that is "
            f"{checked_state.value}"
        )
    if checked_event is _E.DRILL_STARTED and (not switch or latched):
        raise VenueTransitionError(
            "the drill opens an entry: it waits while his switch is OFF or a venue latch stands"
        )
    if row.target in _OPERATING and row.target is not row.source:
        return operating_state(switch_on=switch, venue_latched=latched)
    return row.target


def human_held(state: VenueStateName, *, been_active: bool) -> bool:
    """True when only his act may release a venue in ``state`` (plan MV3: HALTED,
    BLOCKED_PERMISSION, and BLOCKED_MODE once the venue has been ACTIVE). His switch OFF holds a
    venue too, but as a fact rather than a state: every landing reads it (``operating_state``)."""
    checked, flag = _state(state), _flag(been_active, "been_active")
    return checked in {_S.HALTED, _S.BLOCKED_PERMISSION} or (checked is _S.BLOCKED_MODE and flag)


class VenueFacts(BaseModel):
    """What decides whether new entries may open on one venue (plan MV3), as the caller knows it.

    ``state`` is the venue's machine state; ``switch_on`` his switch (the safe box's
    ``venue_switch`` record STARTED); ``live_authorization`` the global ``lva_`` (None: none, or
    voided by STOP LIVE); ``venue_authorization`` the venue's ``vau_`` (None: none, or voided);
    ``venue_latched`` a latch or trip of this venue; ``aggregate_stop`` a trip of the aggregate
    scope; ``global_stop`` a global stop (STOP LIVE, HALT, an engine fault, no brain).

    Raises (on construction):
        ValueError: a field is not of its exact type, or the ``vau_`` is another venue's.
    """

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    venue: VenueId
    state: VenueStateName
    switch_on: StrictBool
    live_authorization: LiveAuthorization | None
    venue_authorization: VenueAuthorization | None
    venue_latched: StrictBool
    aggregate_stop: StrictBool
    global_stop: StrictBool

    @model_validator(mode="after")
    def _own_authorization(self) -> Self:
        authorization = self.venue_authorization
        if authorization is not None and authorization.venue_id is not self.venue:
            raise ValueError("the venue authorization is another venue's")
        return self

    @property
    def authorized(self) -> bool:
        """True when the ``lva_`` exists and the venue's ``vau_`` is bound to it."""
        authorization = self.venue_authorization
        return authorization is not None and authorization.bound_to(self.live_authorization)


def entries_allowed(facts: VenueFacts) -> bool:
    """True iff new entries may open on the venue of ``facts`` (plan MV3): it is ACTIVE, his
    switch is ON, the ``lva_`` exists and the venue's ``vau_`` is bound to it, and no venue latch,
    aggregate stop or global stop stands.

    Raises:
        TypeError: ``facts`` is not a ``VenueFacts``.
    """
    if not isinstance(facts, VenueFacts):
        raise TypeError("not venue facts")
    return (
        facts.state is _S.ACTIVE
        and facts.switch_on
        and facts.live_authorization is not None
        and facts.authorized
        and not facts.venue_latched
        and not facts.aggregate_stop
        and not facts.global_stop
    )


def _state(value: object) -> VenueStateName:
    if not isinstance(value, VenueStateName):
        raise TypeError("not a venue state")
    return value


def _event(value: object) -> VenueStateEvent:
    if not isinstance(value, VenueStateEvent):
        raise TypeError("not a venue state event")
    return value


def _flag(value: object, name: str) -> bool:
    if not isinstance(value, bool):
        raise TypeError(f"{name} is a bool")
    return value
