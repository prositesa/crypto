"""The venue state machine (multi-venue plan .cache/mv-design/PLAN.md section 4.6, task MV3).

The transition table is compared, pair by pair over EVERY (state, event), with an oracle written out
here; every pair the oracle does not name is refused for every actor. The plan's rules are then
checked over the whole table: only his act leaves HALTED and BLOCKED_PERMISSION, and BLOCKED_MODE
once the venue has been ACTIVE (mutation M3-1); a venue never ACTIVE reaches ACTIVE only through its
drill; every state is reachable and none is a trap. ``entries_allowed`` is checked over the whole
truth table of its seven conditions and the fifteen states: only the all-true row on ACTIVE opens
entries (mutation M3-2: entries without a ``vau_``).
"""

import itertools
from collections import deque
from collections.abc import Iterator
from typing import Final

import pytest

from trader_domain import venue_state
from trader_domain.risk_inputs import LiveAuthorization, VenueAuthorization, VenueStateName
from trader_domain.risk_intent import LiveStage
from trader_domain.venue_state import (
    ACTIVE_ENTRANCES,
    KEYED_STATES,
    TRANSITIONS,
    Actor,
    Transition,
    VenueFacts,
    VenueState,
    VenueStateEvent,
    VenueTransitionError,
    allowed_actors,
    entries_allowed,
    human_held,
    next_state,
)
from trader_domain.venues import CredentialKind, VenueId

S: Final = VenueState
E: Final = VenueStateEvent
HUMAN: Final = Actor.HUMAN
SYSTEM: Final = Actor.SYSTEM
H: Final = frozenset({HUMAN})
Y: Final = frozenset({SYSTEM})
B: Final = frozenset({HUMAN, SYSTEM})
N: Final[frozenset[Actor]] = frozenset()

type Row = tuple[VenueStateName, frozenset[Actor], frozenset[Actor]]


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


def outcome(
    state: VenueStateName, event: VenueStateEvent, actor: Actor, *, been_active: bool
) -> VenueStateName | None:
    """``next_state``, or None when it refuses."""
    try:
        return next_state(state, event, actor, been_active=been_active)
    except VenueTransitionError:
        return None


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


@pytest.mark.parametrize("been_active", [False, True])
def test_next_state_follows_the_oracle_for_every_state_event_and_actor(been_active: bool) -> None:
    for state, event in PAIRS:
        row = ORACLE.get((state, event))
        allowed = N if row is None else (row[2] if been_active else row[1])
        assert allowed_actors(state, event, been_active=been_active) == allowed
        for actor in Actor:
            expected = row[0] if row is not None and actor in allowed else None
            assert outcome(state, event, actor, been_active=been_active) == expected, (
                state,
                event,
                actor,
            )


def test_a_refusal_says_why() -> None:
    with pytest.raises(VenueTransitionError, match="LATCHED does not move a venue that is READY"):
        next_state(S.READY, E.LATCHED, SYSTEM, been_active=True)
    with pytest.raises(VenueTransitionError, match="SYSTEM may not cause CLEARED .* HALTED"):
        next_state(S.HALTED, E.CLEARED, SYSTEM, been_active=True)


@pytest.mark.parametrize(
    "call",
    [
        lambda: next_state("ACTIVE", E.HALT, SYSTEM, been_active=True),  # type: ignore[arg-type]
        lambda: next_state(S.ACTIVE, "HALT", SYSTEM, been_active=True),  # type: ignore[arg-type]
        lambda: next_state(S.ACTIVE, E.HALT, "SYSTEM", been_active=True),  # type: ignore[arg-type]
        lambda: next_state(S.ACTIVE, E.HALT, SYSTEM, been_active=1),  # type: ignore[arg-type]
        lambda: allowed_actors(S.ACTIVE, E.HALT, been_active=None),  # type: ignore[arg-type]
        lambda: human_held("HALTED", been_active=False),  # type: ignore[arg-type]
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
    for event in VenueStateEvent:
        for been_active in (False, True):
            assert outcome(S.HALTED, event, SYSTEM, been_active=been_active) is None, event
    assert next_state(S.HALTED, E.CLEARED, HUMAN, been_active=True) is S.READY
    assert next_state(S.HALTED, E.DISCONNECT, HUMAN, been_active=False) is S.DISCONNECTED


@pytest.mark.parametrize("been_active", [False, True])
def test_system_moves_a_human_held_venue_only_to_another_human_held_state(
    been_active: bool,
) -> None:
    for state, event in PAIRS:
        if not human_held(state, been_active=been_active):
            continue
        target = outcome(state, event, SYSTEM, been_active=been_active)
        if target is not None:
            assert human_held(target, been_active=been_active), (state, event, target)
            assert target is not state


def test_blocked_mode_clears_by_itself_before_active_and_only_by_him_after() -> None:
    assert next_state(S.BLOCKED_MODE, E.CLEARED, SYSTEM, been_active=False) is S.READY
    assert outcome(S.BLOCKED_MODE, E.CLEARED, SYSTEM, been_active=True) is None
    assert next_state(S.BLOCKED_MODE, E.CLEARED, HUMAN, been_active=True) is S.READY
    # SYSTEM never moves a blocked mode to a weaker stop (one it could clear by itself)
    for event in (E.READS_FAILED, E.KEY_REJECTED, E.LATCHED):
        assert outcome(S.BLOCKED_MODE, event, SYSTEM, been_active=True) is None


def test_a_venue_never_active_reaches_active_only_through_its_drill() -> None:
    entrances = {
        (state, event, actor)
        for state, event in PAIRS
        for actor in Actor
        if outcome(state, event, actor, been_active=False) is S.ACTIVE
    }
    assert entrances == {(S.DRILL, E.DRILL_PASSED, SYSTEM)}
    assert ACTIVE_ENTRANCES == {E.DRILL_PASSED, E.REACTIVATED, E.SWITCHED_ON, E.CLEARED}


def test_every_way_back_from_a_side_state_passes_ready() -> None:
    for state in (S.UNKNOWN, S.KEY_INVALID, S.BLOCKED_MODE, S.BLOCKED_PERMISSION, S.HALTED):
        targets = {
            outcome(state, E.CLEARED, actor, been_active=been_active)
            for actor in Actor
            for been_active in (False, True)
        }
        assert targets - {None} == {S.READY}, state
    assert next_state(S.READY, E.REACTIVATED, SYSTEM, been_active=True) is S.ACTIVE
    assert outcome(S.READY, E.REACTIVATED, SYSTEM, been_active=False) is None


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
    assert next_state(S.CHECKING, E.CHECK_FAILED, SYSTEM, been_active=False) is S.NOT_CONNECTED
    assert S.CHECKING not in KEYED_STATES
    assert next_state(S.KEY_PENDING, E.KEY_ABANDONED, SYSTEM, been_active=False) is S.NOT_CONNECTED


def test_a_drill_in_progress_is_never_disconnected_and_halt_reaches_every_keyed_state() -> None:
    assert outcome(S.DRILL, E.DISCONNECT, HUMAN, been_active=False) is None
    for state in KEYED_STATES:
        expected = None if state is S.HALTED else S.HALTED
        assert outcome(state, E.HALT, SYSTEM, been_active=True) is expected, state


def _walk(start: tuple[VenueStateName, bool]) -> set[tuple[VenueStateName, bool]]:
    seen = {start}
    queue = deque([start])
    while queue:
        state, been_active = queue.popleft()
        for event, actor in itertools.product(VenueStateEvent, Actor):
            target = outcome(state, event, actor, been_active=been_active)
            if target is not None:
                step = (target, been_active or target is S.ACTIVE)
                if step not in seen:
                    seen.add(step)
                    queue.append(step)
    return seen


def test_every_state_is_reachable_and_none_is_a_trap() -> None:
    reached = _walk((S.CODE_LOCKED, False))
    assert {state for state, _ in reached} == set(VenueState)
    for node in reached:
        assert any(state is S.ACTIVE for state, _ in _walk(node)), node


# --- entries_allowed --------------------------------------------------------------------------

HASH_A: Final = "a" * 64
HASH_B: Final = "b" * 64
LVA: Final = LiveAuthorization(
    confirmation_id="lva_01JE0000000000000000000000",
    limit_set_hash=HASH_A,
    stage=LiveStage.FULL,
    confirmed_utc_ns=1_760_000_000_000_000_000,
)


def vau(venue: VenueId = VenueId.BYBIT, *, limit_set_hash: str = HASH_A) -> VenueAuthorization:
    return VenueAuthorization(
        vau_id="vau_01JD0000000000000000000000",
        venue_id=venue,
        lva_id=LVA.confirmation_id,
        account_fingerprint=HASH_B,
        key_fingerprint=HASH_B,
        signing_algorithm=(
            CredentialKind.KEYPAIR_RSA2048
            if venue is VenueId.BYBIT
            else CredentialKind.KEYPAIR_ED25519
        ),
        permissions_hash=HASH_B,
        limit_set_hash=limit_set_hash,
        recon_clean_utc_ns=1_760_000_000_000_000_000,
        drill_evidence_hash=HASH_B,
        issued_utc_ns=1_760_000_001_000_000_000,
    )


BOUND: Final = vau()
UNBOUND: Final = vau(limit_set_hash=HASH_B)  # minted under another limit set: not bound to LVA
VAU_CHOICES: Final = {"bound": BOUND, "unbound": UNBOUND, "absent": None}


def facts(**overrides: object) -> VenueFacts:
    fields: dict[str, object] = {
        "venue": VenueId.BYBIT,
        "state": S.ACTIVE,
        "switch_on": True,
        "live_authorization": LVA,
        "venue_authorization": BOUND,
        "venue_latched": False,
        "aggregate_stop": False,
        "global_stop": False,
    }
    fields.update(overrides)
    return VenueFacts.model_validate(fields)


def truth_rows() -> Iterator[tuple[dict[str, object], bool]]:
    """Every combination of the conditions, with the oracle's answer."""
    flags = (True, False)
    for state, switch, live, choice, latched, aggregate, stop in itertools.product(
        VenueState, flags, flags, VAU_CHOICES, flags, flags, flags
    ):
        row: dict[str, object] = {
            "state": state,
            "switch_on": switch,
            "live_authorization": LVA if live else None,
            "venue_authorization": VAU_CHOICES[choice],
            "venue_latched": latched,
            "aggregate_stop": aggregate,
            "global_stop": stop,
        }
        allowed = (
            state is S.ACTIVE
            and switch
            and live
            and choice == "bound"
            and not latched
            and not aggregate
            and not stop
        )
        yield row, allowed


def test_entries_open_only_on_the_all_true_row() -> None:
    rows = list(truth_rows())
    assert len(rows) == 15 * 2 * 2 * 3 * 2 * 2 * 2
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
