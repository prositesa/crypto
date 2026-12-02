"""The venue state machine (multi-venue plan .cache/mv-design/PLAN.md section 4.6, task MV3).

The transition table is compared, pair by pair over EVERY (state, event), with an oracle written out
here, and ``next_state`` over every actor, ``been_active`` and pair of facts (his switch, a venue
latch); every pair the oracle does not name is refused for every actor. The plan's rules are then
checked over the whole table: only his act leaves HALTED and BLOCKED_PERMISSION, and BLOCKED_MODE
once the venue has been ACTIVE (mutation M3-1); a venue never ACTIVE reaches ACTIVE only through its
drill; his STOP is accepted in every state and his START in every state but one; no move, and no
path of the program's own events, lands a venue he stopped, or one whose latch stands, in ACTIVE
(plan 4.4: "his per-venue switch OFF ... resume HUMAN"); every state is reachable and none is a
trap. ``entries_allowed`` is checked over the whole truth table of its conditions and the fifteen
states: only the all-true row on ACTIVE opens entries (mutation M3-2: entries without a ``vau_``,
including one minted under an earlier ``lva_``).
"""

import itertools
from collections import deque
from collections.abc import Iterator
from typing import Final

import pytest

from tests.unit.venues.venue_state_support import ANOTHER_LVA, BOUND, LVA, UNBOUND, facts, vau
from trader_domain import venue_state
from trader_domain.risk_inputs import VenueStateName
from trader_domain.venue_state import (
    ACTIVE_ENTRANCES,
    KEYED_STATES,
    TRANSITIONS,
    Actor,
    Transition,
    VenueState,
    VenueStateEvent,
    VenueTransitionError,
    allowed_actors,
    entries_allowed,
    human_held,
    next_state,
    operating_state,
)
from trader_domain.venues import VenueId

S: Final = VenueState
E: Final = VenueStateEvent
HUMAN: Final = Actor.HUMAN
SYSTEM: Final = Actor.SYSTEM
H: Final = frozenset({HUMAN})
Y: Final = frozenset({SYSTEM})
B: Final = frozenset({HUMAN, SYSTEM})
N: Final[frozenset[Actor]] = frozenset()
OPERATING: Final = frozenset({S.ACTIVE, S.PAUSED, S.ENTRY_BLOCKED})
FLAGS: Final = (False, True)

type Row = tuple[VenueStateName, frozenset[Actor], frozenset[Actor]]
type Node = tuple[VenueStateName, bool, bool, bool]
"""(state, been_active, his switch ON, a venue latch standing)."""


def _oracle() -> dict[tuple[VenueStateName, VenueStateEvent], Row]:
    """The plan's machine written out: (state, event) -> (target, actors before, actors after)."""
    rows: dict[tuple[VenueStateName, VenueStateEvent], Row] = {
        (S.CODE_LOCKED, E.LICENSED): (S.NOT_CONNECTED, Y, Y),
        (S.NOT_CONNECTED, E.KEY_BEGUN): (S.KEY_PENDING, H, H),
        (S.DISCONNECTED, E.KEY_BEGUN): (S.KEY_PENDING, H, H),
        (S.KEY_PENDING, E.KEY_ABANDONED): (S.NOT_CONNECTED, B, B),
        (S.KEY_PENDING, E.KEY_SUBMITTED): (S.CHECKING, H, H),
        (S.CHECKING, E.CHECK_FAILED): (S.NOT_CONNECTED, Y, Y),
        (S.CHECKING, E.CHECK_PASSED): (S.READY, Y, Y),
        (S.READY, E.DRILL_STARTED): (S.DRILL, Y, Y),
        (S.DRILL, E.DRILL_PASSED): (S.ACTIVE, Y, Y),
        (S.DRILL, E.DRILL_FAILED): (S.READY, Y, Y),
        (S.READY, E.REACTIVATED): (S.ACTIVE, N, Y),
        (S.PAUSED, E.SWITCHED_ON): (S.ACTIVE, N, H),
        (S.ENTRY_BLOCKED, E.CLEARED): (S.ACTIVE, N, B),
        (S.ACTIVE, E.SWITCHED_OFF): (S.PAUSED, H, H),
        (S.ENTRY_BLOCKED, E.SWITCHED_OFF): (S.PAUSED, H, H),
        (S.ACTIVE, E.LATCHED): (S.ENTRY_BLOCKED, Y, Y),
        (S.UNKNOWN, E.CLEARED): (S.READY, Y, Y),
        (S.KEY_INVALID, E.CLEARED): (S.READY, B, B),
        (S.BLOCKED_MODE, E.CLEARED): (S.READY, B, H),
        (S.BLOCKED_PERMISSION, E.CLEARED): (S.READY, H, H),
        (S.HALTED, E.CLEARED): (S.READY, H, H),
    }
    # his STOP and START in every state: where the state does not mirror his switch it stays
    for state in VenueState:
        if state not in {S.ACTIVE, S.ENTRY_BLOCKED}:
            rows[state, E.SWITCHED_OFF] = (state, H, H)
        if state is not S.PAUSED:
            rows[state, E.SWITCHED_ON] = (state, H, H)
    for state in (S.READY, S.ACTIVE, S.PAUSED, S.ENTRY_BLOCKED):
        rows[state, E.READS_FAILED] = (S.UNKNOWN, Y, Y)
    for state in (S.READY, S.DRILL, S.ACTIVE, S.PAUSED, S.ENTRY_BLOCKED, S.UNKNOWN):
        rows[state, E.KEY_REJECTED] = (S.KEY_INVALID, Y, Y)
    for state in (S.READY, S.DRILL, S.ACTIVE, S.PAUSED, S.ENTRY_BLOCKED):
        rows[state, E.MODE_REFUSED] = (S.BLOCKED_MODE, Y, Y)
    for state in (
        S.READY, S.DRILL, S.ACTIVE, S.PAUSED, S.ENTRY_BLOCKED, S.UNKNOWN, S.BLOCKED_MODE,
    ):  # fmt: skip
        rows[state, E.PERMISSION_REFUSED] = (S.BLOCKED_PERMISSION, Y, Y)
    for state in (
        S.READY, S.DRILL, S.ACTIVE, S.PAUSED, S.ENTRY_BLOCKED, S.UNKNOWN, S.BLOCKED_MODE,
        S.BLOCKED_PERMISSION, S.KEY_INVALID,
    ):  # fmt: skip
        rows[state, E.HALT] = (S.HALTED, B, B)
    for state in (
        S.READY, S.ACTIVE, S.PAUSED, S.ENTRY_BLOCKED, S.UNKNOWN, S.BLOCKED_MODE,
        S.BLOCKED_PERMISSION, S.KEY_INVALID, S.HALTED,
    ):  # fmt: skip
        rows[state, E.DISCONNECT] = (S.DISCONNECTED, H, H)
    return rows


ORACLE: Final = _oracle()
PAIRS: Final = list(itertools.product(VenueState, VenueStateEvent))


def contradicts(event: VenueStateEvent, switch_on: bool, venue_latched: bool) -> bool:
    """True when the facts after ``event`` contradict it."""
    return (
        (event is E.SWITCHED_OFF and switch_on)
        or (event is E.SWITCHED_ON and not switch_on)
        or (event is E.LATCHED and not venue_latched)
    )


def facts_of(event: VenueStateEvent) -> list[tuple[bool, bool]]:
    """Every (switch_on, venue_latched) that agrees with ``event``."""
    return [pair for pair in itertools.product(FLAGS, FLAGS) if not contradicts(event, *pair)]


def landing(switch_on: bool, venue_latched: bool) -> VenueStateName:
    """The plan's landing written out: his switch first, then the venue's latches."""
    if not switch_on:
        return S.PAUSED
    return S.ENTRY_BLOCKED if venue_latched else S.ACTIVE


def expected(
    state: VenueStateName,
    event: VenueStateEvent,
    actor: Actor,
    *,
    been_active: bool,
    switch_on: bool,
    venue_latched: bool,
) -> VenueStateName | None:
    """What the oracle says ``next_state`` gives on facts that agree with the event."""
    row = ORACLE.get((state, event))
    if row is None or actor not in (row[2] if been_active else row[1]):
        return None
    if event is E.DRILL_STARTED and (not switch_on or venue_latched):
        return None
    target = row[0]
    if target in OPERATING and target is not state:
        return landing(switch_on, venue_latched)
    return target


def move(
    state: VenueStateName,
    event: VenueStateEvent,
    actor: Actor,
    *,
    been_active: bool = True,
    switch_on: bool = True,
    venue_latched: bool = False,
) -> VenueStateName:
    """``next_state`` on the facts of a started venue with no latch, unless overridden."""
    return next_state(
        state,
        event,
        actor,
        been_active=been_active,
        switch_on=switch_on,
        venue_latched=venue_latched,
    )


def outcome(
    state: VenueStateName,
    event: VenueStateEvent,
    actor: Actor,
    *,
    been_active: bool = True,
    switch_on: bool = True,
    venue_latched: bool = False,
) -> VenueStateName | None:
    """``move``, or None when it refuses."""
    try:
        return move(
            state,
            event,
            actor,
            been_active=been_active,
            switch_on=switch_on,
            venue_latched=venue_latched,
        )
    except VenueTransitionError:
        return None


def every_call() -> Iterator[tuple[VenueStateName, VenueStateEvent, Actor, dict[str, bool]]]:
    """Every (state, event, actor) with every ``next_state`` flags that agree with the event."""
    for (state, event), actor, been_active in itertools.product(PAIRS, Actor, FLAGS):
        for switch_on, latched in facts_of(event):
            flags = {"been_active": been_active, "switch_on": switch_on, "venue_latched": latched}
            yield state, event, actor, flags


# --- the vocabulary ---------------------------------------------------------------------------


def test_the_states_are_the_plans_and_the_risk_inputs_own_enum() -> None:
    assert VenueState is VenueStateName
    assert [state.value for state in VenueState] == [
        "CODE_LOCKED", "NOT_CONNECTED", "KEY_PENDING", "CHECKING", "READY", "DRILL", "ACTIVE",
        "PAUSED", "ENTRY_BLOCKED", "UNKNOWN", "BLOCKED_MODE", "BLOCKED_PERMISSION", "KEY_INVALID",
        "HALTED", "DISCONNECTED",
    ]  # fmt: skip
    assert [actor.value for actor in Actor] == ["HUMAN", "SYSTEM"]


def test_the_events_are_pinned() -> None:
    assert [event.value for event in VenueStateEvent] == [
        "LICENSED", "KEY_BEGUN", "KEY_ABANDONED", "KEY_SUBMITTED", "CHECK_PASSED", "CHECK_FAILED",
        "DRILL_STARTED", "DRILL_PASSED", "DRILL_FAILED", "REACTIVATED", "SWITCHED_OFF",
        "SWITCHED_ON", "LATCHED", "READS_FAILED", "KEY_REJECTED", "MODE_REFUSED",
        "PERMISSION_REFUSED", "HALT", "CLEARED", "DISCONNECT",
    ]  # fmt: skip
    assert set(venue_state.__all__) >= {
        "VenueState", "VenueStateEvent", "Actor", "next_state", "entries_allowed",
        "operating_state",
    }  # fmt: skip


def test_a_key_is_stored_exactly_in_the_states_past_the_first_connect_check() -> None:
    assert set(KEYED_STATES) == set(VenueState) - {
        S.CODE_LOCKED, S.NOT_CONNECTED, S.KEY_PENDING, S.CHECKING, S.DISCONNECTED,
    }  # fmt: skip


# --- the table, pair by pair ------------------------------------------------------------------


def test_the_table_is_the_oracle() -> None:
    assert set(TRANSITIONS) == set(ORACLE)
    for (state, event), (target, before, after) in ORACLE.items():
        row = TRANSITIONS[state, event]
        assert (row.source, row.event, row.target) == (state, event, target)
        assert (row.before, row.after) == (before, after), (state, event)


@pytest.mark.parametrize("been_active", FLAGS)
def test_next_state_follows_the_oracle_for_every_state_event_actor_and_fact(
    been_active: bool,
) -> None:
    for state, event in PAIRS:
        row = ORACLE.get((state, event))
        allowed = N if row is None else (row[2] if been_active else row[1])
        assert allowed_actors(state, event, been_active=been_active) == allowed
        for actor, (switch_on, latched) in itertools.product(Actor, facts_of(event)):
            flags = {"been_active": been_active, "switch_on": switch_on, "venue_latched": latched}
            got = outcome(state, event, actor, **flags)
            assert got == expected(state, event, actor, **flags), (state, event, actor, flags)


def test_a_refusal_says_why() -> None:
    with pytest.raises(VenueTransitionError, match="LATCHED does not move a venue that is READY"):
        move(S.READY, E.LATCHED, SYSTEM, venue_latched=True)
    with pytest.raises(
        VenueTransitionError, match=r"SYSTEM may not cause CLEARED on a venue that is HALTED"
    ):
        move(S.HALTED, E.CLEARED, SYSTEM)


@pytest.mark.parametrize(
    "call",
    [
        lambda: move("ACTIVE", E.HALT, SYSTEM),  # type: ignore[arg-type]
        lambda: move(S.ACTIVE, "HALT", SYSTEM),  # type: ignore[arg-type]
        lambda: move(S.ACTIVE, E.HALT, "SYSTEM"),  # type: ignore[arg-type]
        lambda: move(S.ACTIVE, E.HALT, SYSTEM, been_active=1),  # type: ignore[arg-type]
        lambda: move(S.ACTIVE, E.HALT, SYSTEM, switch_on=1),  # type: ignore[arg-type]
        lambda: move(S.ACTIVE, E.HALT, SYSTEM, venue_latched=None),  # type: ignore[arg-type]
        lambda: allowed_actors(S.ACTIVE, E.HALT, been_active=None),  # type: ignore[arg-type]
        lambda: allowed_actors("ACTIVE", E.HALT, been_active=True),  # type: ignore[arg-type]
        lambda: allowed_actors(S.ACTIVE, "HALT", been_active=True),  # type: ignore[arg-type]
        lambda: human_held("HALTED", been_active=False),  # type: ignore[arg-type]
        lambda: human_held(S.HALTED, been_active="x"),  # type: ignore[arg-type]
        lambda: human_held(S.BLOCKED_PERMISSION, been_active=None),  # type: ignore[arg-type]
        lambda: operating_state(switch_on=1, venue_latched=False),  # type: ignore[arg-type]
        lambda: operating_state(switch_on=False, venue_latched="x"),  # type: ignore[arg-type]
    ],
)
def test_arguments_of_another_type_are_refused(call: object) -> None:
    assert callable(call)
    with pytest.raises(TypeError):
        call()


def test_the_table_refuses_two_rows_for_one_pair() -> None:
    row = Transition(S.ACTIVE, E.HALT, S.HALTED, B, B)
    with pytest.raises(AssertionError, match="one transition per state and event"):
        venue_state._table([row, row])


# --- the plan's rules over the whole table ----------------------------------------------------


def test_the_human_held_states_are_the_plans() -> None:
    held = {state for state in VenueState if human_held(state, been_active=False)}
    assert held == {S.HALTED, S.BLOCKED_PERMISSION}
    held = {state for state in VenueState if human_held(state, been_active=True)}
    assert held == {S.HALTED, S.BLOCKED_PERMISSION, S.BLOCKED_MODE}


def test_system_never_leaves_halted() -> None:
    """Mutation M3-1: SYSTEM may leave HALTED."""
    for state, event, actor, flags in every_call():
        if state is S.HALTED and actor is SYSTEM:
            assert outcome(state, event, actor, **flags) is None, (event, flags)
    assert move(S.HALTED, E.CLEARED, HUMAN) is S.READY
    assert move(S.HALTED, E.DISCONNECT, HUMAN, been_active=False) is S.DISCONNECTED


def test_system_moves_a_human_held_venue_only_to_another_human_held_state() -> None:
    for state, event, actor, flags in every_call():
        if actor is not SYSTEM or not human_held(state, been_active=flags["been_active"]):
            continue
        target = outcome(state, event, actor, **flags)
        if target is not None:
            assert human_held(target, been_active=flags["been_active"]), (state, event, target)
            assert target is not state


def test_blocked_mode_clears_by_itself_before_active_and_only_by_him_after() -> None:
    assert outcome(S.BLOCKED_MODE, E.CLEARED, SYSTEM, been_active=False) is S.READY
    assert outcome(S.BLOCKED_MODE, E.CLEARED, SYSTEM, been_active=True) is None
    assert outcome(S.BLOCKED_MODE, E.CLEARED, HUMAN, been_active=True) is S.READY
    # SYSTEM never moves a blocked mode to a weaker stop (one it could clear by itself)
    for event in (E.READS_FAILED, E.KEY_REJECTED, E.LATCHED):
        assert outcome(S.BLOCKED_MODE, event, SYSTEM, venue_latched=True) is None


def test_a_venue_never_active_reaches_active_only_through_its_drill() -> None:
    entrances = {
        (state, event, actor)
        for state, event, actor, flags in every_call()
        if not flags["been_active"]
        and state is not S.ACTIVE
        and outcome(state, event, actor, **flags) is S.ACTIVE
    }
    assert entrances == {(S.DRILL, E.DRILL_PASSED, SYSTEM)}
    assert {E.DRILL_PASSED, E.REACTIVATED, E.SWITCHED_ON, E.CLEARED} == ACTIVE_ENTRANCES


def test_every_way_back_from_unknown_key_invalid_blocked_and_halted_passes_ready() -> None:
    for side in (S.UNKNOWN, S.KEY_INVALID, S.BLOCKED_MODE, S.BLOCKED_PERMISSION, S.HALTED):
        targets = {
            outcome(state, event, actor, **flags)
            for state, event, actor, flags in every_call()
            if state is side and event is E.CLEARED
        }
        assert targets - {None} == {S.READY}, side
    assert outcome(S.READY, E.REACTIVATED, SYSTEM, been_active=True) is S.ACTIVE
    assert outcome(S.READY, E.REACTIVATED, SYSTEM, been_active=False) is None


def test_paused_and_entry_blocked_return_to_operation_directly_only_once_active() -> None:
    assert outcome(S.PAUSED, E.SWITCHED_ON, HUMAN, been_active=True) is S.ACTIVE
    assert outcome(S.PAUSED, E.SWITCHED_ON, HUMAN, been_active=False) is None
    assert outcome(S.ENTRY_BLOCKED, E.CLEARED, SYSTEM, been_active=True) is S.ACTIVE
    assert outcome(S.ENTRY_BLOCKED, E.CLEARED, HUMAN, been_active=True) is S.ACTIVE
    for actor in Actor:
        assert outcome(S.ENTRY_BLOCKED, E.CLEARED, actor, been_active=False) is None


def test_his_acts_and_the_programs_acts_are_apart() -> None:
    human_only = {E.KEY_BEGUN, E.KEY_SUBMITTED, E.SWITCHED_OFF, E.SWITCHED_ON, E.DISCONNECT}
    system_only = {
        E.LICENSED, E.CHECK_PASSED, E.CHECK_FAILED, E.DRILL_STARTED, E.DRILL_PASSED,
        E.DRILL_FAILED, E.REACTIVATED, E.LATCHED, E.READS_FAILED, E.KEY_REJECTED,
        E.MODE_REFUSED, E.PERMISSION_REFUSED,
    }  # fmt: skip
    for row in TRANSITIONS.values():
        actors = row.before | row.after
        if row.event in human_only:
            assert actors == H, row
        if row.event in system_only:
            assert actors == Y, row


def test_a_first_connect_check_that_fails_stores_nothing() -> None:
    assert outcome(S.CHECKING, E.CHECK_FAILED, SYSTEM, been_active=False) is S.NOT_CONNECTED
    assert S.CHECKING not in KEYED_STATES
    assert outcome(S.KEY_PENDING, E.KEY_ABANDONED, SYSTEM, been_active=False) is S.NOT_CONNECTED


def test_a_drill_in_progress_is_never_disconnected_and_halt_reaches_every_keyed_state() -> None:
    assert outcome(S.DRILL, E.DISCONNECT, HUMAN, been_active=False) is None
    for state in KEYED_STATES:
        expected_state = None if state is S.HALTED else S.HALTED
        assert outcome(state, E.HALT, SYSTEM, been_active=True) is expected_state, state


# --- his switch and the venue's latches (plan 4.4: "his per-venue switch OFF ... HUMAN") -------


def test_the_landing_is_his_switch_first_then_the_latches() -> None:
    landings = {
        (switch_on, latched): operating_state(switch_on=switch_on, venue_latched=latched)
        for switch_on, latched in itertools.product(FLAGS, FLAGS)
    }
    assert landings == {
        (False, False): S.PAUSED,
        (False, True): S.PAUSED,
        (True, True): S.ENTRY_BLOCKED,
        (True, False): S.ACTIVE,
    }


@pytest.mark.parametrize("been_active", FLAGS)
def test_his_stop_is_accepted_in_every_state(been_active: bool) -> None:
    """Readme row "Per-exchange trading switches": he can switch any exchange off at any time, and
    stopping never waits for anything."""
    for state, latched in itertools.product(VenueState, FLAGS):
        flags = {"been_active": been_active, "switch_on": False, "venue_latched": latched}
        got = move(state, E.SWITCHED_OFF, HUMAN, **flags)
        assert got is (S.PAUSED if state in OPERATING else state), (state, latched)
        assert outcome(state, E.SWITCHED_OFF, SYSTEM, **flags) is None


def test_his_start_is_accepted_in_every_state_but_a_paused_venue_never_active() -> None:
    for state, latched in itertools.product(VenueState, FLAGS):
        got = move(state, E.SWITCHED_ON, HUMAN, venue_latched=latched)
        if state is S.PAUSED:
            assert got is (S.ENTRY_BLOCKED if latched else S.ACTIVE)
        else:
            assert got is state, (state, latched)
        before = outcome(state, E.SWITCHED_ON, HUMAN, been_active=False, venue_latched=latched)
        assert before is (None if state is S.PAUSED else state), (state, latched)


def test_no_move_lands_in_operation_while_his_switch_is_off() -> None:
    for state, event, actor, flags in every_call():
        if not flags["switch_on"]:
            target = outcome(state, event, actor, **flags)
            assert target not in {S.ACTIVE, S.ENTRY_BLOCKED}, (state, event, actor, flags)


def test_no_move_lands_in_active_while_a_venue_latch_stands() -> None:
    for state, event, actor, flags in every_call():
        if flags["venue_latched"] and state is not S.ACTIVE:
            target = outcome(state, event, actor, **flags)
            assert target is not S.ACTIVE, (state, event, actor, flags)


def _path(
    start: VenueStateName,
    steps: list[tuple[VenueStateEvent, Actor]],
    *,
    switch_on: bool,
    venue_latched: bool,
) -> list[VenueStateName]:
    states = [start]
    for event, actor in steps:
        states.append(
            move(states[-1], event, actor, switch_on=switch_on, venue_latched=venue_latched)
        )
    return states


def test_a_round_trip_through_a_side_state_keeps_his_switch_and_the_latch() -> None:
    """The review's traces: before the landing rule each of them ended in ACTIVE."""
    back = [(E.READS_FAILED, SYSTEM), (E.CLEARED, SYSTEM), (E.REACTIVATED, SYSTEM)]
    stopped = _path(S.PAUSED, back, switch_on=False, venue_latched=False)
    assert stopped == [S.PAUSED, S.UNKNOWN, S.READY, S.PAUSED]
    latched = _path(S.ENTRY_BLOCKED, back, switch_on=True, venue_latched=True)
    assert latched == [S.ENTRY_BLOCKED, S.UNKNOWN, S.READY, S.ENTRY_BLOCKED]
    halted = [(E.HALT, SYSTEM), (E.CLEARED, HUMAN), (E.REACTIVATED, SYSTEM)]
    assert _path(S.PAUSED, halted, switch_on=False, venue_latched=False)[-1] is S.PAUSED
    stop = move(S.ENTRY_BLOCKED, E.SWITCHED_OFF, HUMAN, switch_on=False, venue_latched=True)
    start = move(stop, E.SWITCHED_ON, HUMAN, venue_latched=True)
    assert (stop, start) == (S.PAUSED, S.ENTRY_BLOCKED)
    assert move(S.ENTRY_BLOCKED, E.CLEARED, SYSTEM, switch_on=False) is S.PAUSED
    assert move(S.DRILL, E.DRILL_PASSED, SYSTEM, been_active=False, switch_on=False) is S.PAUSED
    assert move(S.ACTIVE, E.LATCHED, SYSTEM, switch_on=False, venue_latched=True) is S.PAUSED


def test_the_drill_waits_for_his_switch_and_the_latches() -> None:
    assert outcome(S.READY, E.DRILL_STARTED, SYSTEM, been_active=False) is S.DRILL
    for switch_on, latched in ((False, False), (False, True), (True, True)):
        with pytest.raises(VenueTransitionError, match="the drill opens an entry"):
            move(S.READY, E.DRILL_STARTED, SYSTEM, switch_on=switch_on, venue_latched=latched)


def test_the_facts_must_agree_with_the_event() -> None:
    cases = [
        (S.ACTIVE, E.SWITCHED_OFF, HUMAN, True, False),
        (S.PAUSED, E.SWITCHED_ON, HUMAN, False, False),
        (S.ACTIVE, E.LATCHED, SYSTEM, True, False),
        (S.HALTED, E.SWITCHED_OFF, HUMAN, True, True),
    ]
    for state, event, actor, switch_on, latched in cases:
        with pytest.raises(ValueError, match=f"the facts contradict {event.value}") as caught:
            move(state, event, actor, switch_on=switch_on, venue_latched=latched)
        assert not isinstance(caught.value, VenueTransitionError)


def _graph(actors: tuple[Actor, ...], latches: tuple[bool, ...]) -> dict[Node, set[Node]]:
    """The moves from every node by ``actors``, while the latch takes any of ``latches`` (his
    switch changes only by his STOP and START)."""
    nodes: list[Node] = list(itertools.product(VenueState, FLAGS, FLAGS, FLAGS))
    edges: dict[Node, set[Node]] = {node: set() for node in nodes}
    for node, event, actor, latched_after in itertools.product(
        nodes, VenueStateEvent, actors, latches
    ):
        state, been_active, switch_on, _ = node
        switch_after = {E.SWITCHED_OFF: False, E.SWITCHED_ON: True}.get(event, switch_on)
        if contradicts(event, switch_after, latched_after):
            continue
        flags = {"been_active": been_active, "switch_on": switch_after}
        target = outcome(state, event, actor, **flags, venue_latched=latched_after)
        if target is not None:
            active_after = been_active or event is E.DRILL_PASSED
            edges[node].add((target, active_after, switch_after, latched_after))
    return edges


def _reach(edges: dict[Node, set[Node]], starts: set[Node]) -> set[Node]:
    seen = set(starts)
    queue = deque(starts)
    while queue:
        for step in edges[queue.popleft()]:
            if step not in seen:
                seen.add(step)
                queue.append(step)
    return seen


def test_no_path_of_the_programs_own_events_restarts_a_venue_he_stopped() -> None:
    """His switch OFF holds through every SYSTEM path (the latch free); a standing latch holds
    through every path of anyone's events."""
    system = _graph((SYSTEM,), FLAGS)
    reached = {node[0] for node in _reach(system, {(S.PAUSED, True, False, False)})}
    assert reached & {S.ACTIVE, S.ENTRY_BLOCKED} == set()
    assert reached >= {S.UNKNOWN, S.READY, S.HALTED, S.KEY_INVALID}
    latched = _graph(tuple(Actor), (True,))
    reached = {node[0] for node in _reach(latched, {(S.ENTRY_BLOCKED, True, True, True)})}
    assert S.ACTIVE not in reached
    assert reached >= {S.PAUSED, S.UNKNOWN, S.READY, S.HALTED}


def test_every_state_is_reachable_and_none_is_a_trap() -> None:
    edges = _graph(tuple(Actor), FLAGS)
    reached = _reach(edges, {(S.CODE_LOCKED, False, False, False)})
    assert {node[0] for node in reached} == set(VenueState)
    reverse: dict[Node, set[Node]] = {node: set() for node in edges}
    for node, steps in edges.items():
        for step in steps:
            reverse[step].add(node)
    can_trade = _reach(reverse, {node for node in edges if node[0] is S.ACTIVE})
    assert reached <= can_trade, reached - can_trade


# --- entries_allowed --------------------------------------------------------------------------

LIVE_CHOICES: Final = {"lva": LVA, "another": ANOTHER_LVA, "absent": None}
VAU_CHOICES: Final = {"bound": BOUND, "unbound": UNBOUND, "absent": None}


def truth_rows() -> Iterator[tuple[dict[str, object], bool]]:
    """Every combination of the conditions, with the oracle's answer."""
    for state, switch, live, choice, latched, aggregate, stop in itertools.product(
        VenueState, FLAGS, LIVE_CHOICES, VAU_CHOICES, FLAGS, FLAGS, FLAGS
    ):
        row: dict[str, object] = {
            "state": state,
            "switch_on": switch,
            "live_authorization": LIVE_CHOICES[live],
            "venue_authorization": VAU_CHOICES[choice],
            "venue_latched": latched,
            "aggregate_stop": aggregate,
            "global_stop": stop,
        }
        allowed = (
            state is S.ACTIVE
            and switch
            and live == "lva"
            and choice == "bound"
            and not latched
            and not aggregate
            and not stop
        )
        yield row, allowed


def test_entries_open_only_on_the_all_true_row() -> None:
    rows = list(truth_rows())
    assert len(rows) == 15 * 2 * 3 * 3 * 2 * 2 * 2
    opened = [row for row, allowed in rows if allowed]
    assert len(opened) == 1
    for row, allowed in rows:
        assert entries_allowed(facts(**row)) is allowed, row


def test_entries_never_open_without_a_bound_venue_authorization() -> None:
    """Mutation M3-2: entries allowed without the vau_."""
    assert entries_allowed(facts()) is True
    assert entries_allowed(facts(venue_authorization=None)) is False
    assert entries_allowed(facts(venue_authorization=UNBOUND)) is False
    assert entries_allowed(facts(live_authorization=None)) is False
    assert facts(live_authorization=None).authorized is False
    # a vau_ of an earlier lva_ with the same limit set (STOP LIVE, then a new GO LIVE: plan C12)
    stale = facts(live_authorization=ANOTHER_LVA)
    assert stale.authorized is False
    assert entries_allowed(stale) is False


def test_the_facts_refuse_another_venues_authorization_and_loose_types() -> None:
    with pytest.raises(ValueError, match="another venue's"):
        facts(venue_authorization=vau(VenueId.BINANCE))
    with pytest.raises(ValueError, match="switch_on"):
        facts(switch_on=1)
    with pytest.raises(ValueError, match="state"):
        facts(state="ACTIVE")
    with pytest.raises(ValueError, match="extra"):
        facts(note="x")
    with pytest.raises(TypeError, match="not venue facts"):
        entries_allowed(object())  # type: ignore[arg-type]
