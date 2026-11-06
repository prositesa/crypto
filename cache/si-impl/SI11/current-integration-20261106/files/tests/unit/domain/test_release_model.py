"""FN31 release activation and rollback contracts; no real release is activated."""

import ast
from collections.abc import Callable
from dataclasses import MISSING, fields, replace
from typing import Any, Final, cast

import pytest

from tests.conftest import PROJECT_ROOT
from trader_domain.release_model import (
    CRASH_ROLLBACK_LIMIT,
    DISK_FREE_MIN_GIB,
    GATE_ORDER,
    ReleaseFacts,
    ReleaseGate,
    ReleaseProgress,
    ReleaseRefusalCode,
    ReleaseRefusalError,
    ReleaseState,
    ResumePath,
    apply_gate,
    begin_activation,
    record_human_stop,
    resume_path,
)

# Every fact at its passing value. disk_free_gib is the literal 10 GiB of FN31, not the
# module constant, so a changed constant is caught.
_PASSING: Final[dict[str, object]] = {
    "live_authorized": False,
    "update_hold": False,
    "brain_release": False,
    "brain_disarmed": False,
    "halt_active": False,
    "human_stop_active": False,
    "order_in_flight": False,
    "positions_verified": True,
    "snapshot_complete": True,
    "disk_free_gib": 10,
    "selfcheck_passed": True,
}
_BOOL_FACTS: Final = (
    "live_authorized",
    "update_hold",
    "brain_release",
    "brain_disarmed",
    "halt_active",
    "human_stop_active",
    "order_in_flight",
    "positions_verified",
    "snapshot_complete",
    "selfcheck_passed",
)
_CAUSES: Final = [(gate, "verdict") for gate in GATE_ORDER] + [(ReleaseGate.G8, "crash")]


def _facts(**changes: object) -> ReleaseFacts:
    return ReleaseFacts(**cast("Any", {**_PASSING, **changes}))


def _live() -> ReleaseProgress:
    return begin_activation(_facts(live_authorized=True, update_hold=True))


def _apply_gate(
    progress: ReleaseProgress,
    gate: ReleaseGate,
    passed: bool = True,
    previous_schema_supported: bool = True,
    crashes_in_10m: int = 0,
) -> ReleaseProgress:
    return apply_gate(
        progress,
        gate,
        passed=passed,
        previous_schema_supported=previous_schema_supported,
        crashes_in_10m=crashes_in_10m,
    )


def _pass(progress: ReleaseProgress, count: int) -> ReleaseProgress:
    for _ in range(count):
        assert progress.next_gate is not None
        progress = _apply_gate(progress, progress.next_gate)
    return progress


def _fail(progress: ReleaseProgress, cause: str, *, schema: bool = True) -> ReleaseProgress:
    gate = progress.next_gate
    assert gate is not None
    if cause == "crash":
        return _apply_gate(
            progress, gate, previous_schema_supported=schema, crashes_in_10m=CRASH_ROLLBACK_LIMIT
        )
    return _apply_gate(progress, gate, passed=False, previous_schema_supported=schema)


def _fail_forward_at(
    gate: ReleaseGate, cause: str = "verdict", *, schema: bool = True
) -> ReleaseProgress:
    progress = _pass(_live(), GATE_ORDER.index(gate))
    assert progress.next_gate is gate
    return _fail(progress, cause, schema=schema)


_BASE_PROGRESS: Final[dict[str, object]] = {
    "state": ReleaseState.INSTALLED,
    "next_gate": None,
    "lva_at_start": False,
    "update_hold": False,
    "brain_release": False,
    "brain_disarmed": False,
}


def _progress(state: ReleaseState, **changes: object) -> ReleaseProgress:
    return ReleaseProgress(**cast("Any", {**_BASE_PROGRESS, "state": state, **changes}))


# --- vocabulary --------------------------------------------------------------------------------


def test_deadlines_are_exact() -> None:
    assert {gate: gate.deadline_s for gate in ReleaseGate} == {
        ReleaseGate.G1: 30,
        ReleaseGate.G2: 60,
        ReleaseGate.G3: 60,
        ReleaseGate.G4: 60,
        ReleaseGate.G5: 120,
        ReleaseGate.G6: 120,
        ReleaseGate.G7: 30,
        ReleaseGate.G8: 600,
    }


def test_limits_are_exact() -> None:
    assert DISK_FREE_MIN_GIB == 10
    assert CRASH_ROLLBACK_LIMIT == 3


def test_gate_order_starts_at_g1_and_g0_is_deferred() -> None:
    """P17 AMENDMENT 3 adds G0 "safe box READY" in SI22; this pin must change with it."""
    assert tuple(ReleaseGate) == GATE_ORDER
    assert [gate.value for gate in GATE_ORDER] == ["G1", "G2", "G3", "G4", "G5", "G6", "G7", "G8"]
    assert "G0" not in ReleaseGate.__members__
    assert begin_activation(_facts()).next_gate is ReleaseGate.G1


def test_resume_paths_never_resume_by_themselves() -> None:
    assert {path.value for path in ResumePath} == {"WAIT", "PREDICATE", "HUMAN"}


def test_refusal_error_is_typed() -> None:
    with pytest.raises(ReleaseRefusalError) as caught:
        begin_activation(_facts(order_in_flight=True))
    assert isinstance(caught.value, ValueError)
    assert caught.value.code is ReleaseRefusalCode.ORDER_IN_FLIGHT


# --- facts are fail-closed -----------------------------------------------------------------------


def test_facts_have_no_defaults() -> None:
    with pytest.raises(TypeError):
        ReleaseFacts()  # type: ignore[call-arg]
    assert {field.name for field in fields(ReleaseFacts)} == set(_PASSING)
    for field in fields(ReleaseFacts):
        assert field.default is MISSING
        assert field.default_factory is MISSING


@pytest.mark.parametrize("name", list(_PASSING))
def test_every_fact_is_required(name: str) -> None:
    kwargs = {key: value for key, value in _PASSING.items() if key != name}
    with pytest.raises(TypeError, match=name):
        ReleaseFacts(**cast("Any", kwargs))


def test_bool_fact_list_covers_every_bool_fact() -> None:
    assert {field.name for field in fields(ReleaseFacts) if field.type is bool} == set(_BOOL_FACTS)


@pytest.mark.parametrize("name", _BOOL_FACTS)
@pytest.mark.parametrize("value", ["false", "true", 0, 1, None])
def test_bool_facts_must_be_native(name: str, value: object) -> None:
    with pytest.raises(TypeError, match=f"{name} must be a native bool"):
        _facts(**{name: value})


@pytest.mark.parametrize("value", [-1, True, 10.0, "10", None])
def test_disk_free_must_be_a_native_nonnegative_integer(value: object) -> None:
    with pytest.raises(ValueError, match="disk_free_gib"):
        _facts(disk_free_gib=value)


def test_passing_facts_start_the_first_gate() -> None:
    progress = begin_activation(_facts())
    assert progress.state is ReleaseState.ACTIVATING
    assert progress.next_gate is ReleaseGate.G1
    assert progress.history == ()
    assert not progress.lva_at_start
    assert not progress.update_hold
    assert not progress.human_stop
    assert resume_path(progress) is ResumePath.WAIT


def test_begin_activation_refuses_non_facts() -> None:
    with pytest.raises(TypeError, match="ReleaseFacts"):
        begin_activation(cast("Any", dict(_PASSING)))


# --- preconditions -------------------------------------------------------------------------------


def test_live_requires_update_hold_and_brain_requires_disarm() -> None:
    with pytest.raises(ReleaseRefusalError, match=ReleaseRefusalCode.UPDATE_HOLD_REQUIRED.value):
        begin_activation(_facts(live_authorized=True))
    with pytest.raises(ReleaseRefusalError, match=ReleaseRefusalCode.BRAIN_ARMED.value):
        begin_activation(_facts(brain_release=True))
    with pytest.raises(ReleaseRefusalError, match=ReleaseRefusalCode.BRAIN_ARMED.value):
        begin_activation(_facts(live_authorized=True, brain_release=True))


@pytest.mark.parametrize(
    ("changes", "code"),
    [
        ({"order_in_flight": True}, ReleaseRefusalCode.ORDER_IN_FLIGHT),
        ({"positions_verified": False}, ReleaseRefusalCode.UNPROTECTED),
        ({"snapshot_complete": False}, ReleaseRefusalCode.SNAPSHOT_REQUIRED),
        ({"disk_free_gib": 9}, ReleaseRefusalCode.DISK_LOW),
        ({"disk_free_gib": 0}, ReleaseRefusalCode.DISK_LOW),
        ({"selfcheck_passed": False}, ReleaseRefusalCode.SELFCHECK_FAILED),
        ({"halt_active": True}, ReleaseRefusalCode.HALT_ACTIVE),
        ({"human_stop_active": True}, ReleaseRefusalCode.HUMAN_STOP_ACTIVE),
        ({"update_hold": True}, ReleaseRefusalCode.LVA_VOIDED),
    ],
)
@pytest.mark.parametrize(
    "kind",
    [
        {},
        {"live_authorized": True, "update_hold": True},
        {"brain_release": True, "brain_disarmed": True},
    ],
)
def test_precondition_refusals(
    changes: dict[str, object], code: ReleaseRefusalCode, kind: dict[str, object]
) -> None:
    facts = {**kind, **changes}
    if code is ReleaseRefusalCode.LVA_VOIDED:
        facts["live_authorized"] = False
    with pytest.raises(ReleaseRefusalError) as caught:
        begin_activation(_facts(**facts))
    assert caught.value.code is code


def test_hold_with_a_voided_lva_is_a_typed_refusal() -> None:
    facts = _facts(update_hold=True, live_authorized=False)
    assert facts.update_hold
    assert not facts.live_authorized
    with pytest.raises(ReleaseRefusalError) as caught:
        begin_activation(facts)
    assert caught.value.code is ReleaseRefusalCode.LVA_VOIDED


def test_halt_and_human_stop_outrank_every_other_refusal() -> None:
    blocked = {"order_in_flight": True, "positions_verified": False, "live_authorized": True}
    with pytest.raises(ReleaseRefusalError, match=ReleaseRefusalCode.HALT_ACTIVE.value):
        begin_activation(_facts(halt_active=True, human_stop_active=True, **blocked))
    with pytest.raises(ReleaseRefusalError, match=ReleaseRefusalCode.HUMAN_STOP_ACTIVE.value):
        begin_activation(_facts(human_stop_active=True, **blocked))


def test_disk_at_exactly_ten_gib_passes() -> None:
    assert begin_activation(_facts(disk_free_gib=10)).state is ReleaseState.ACTIVATING


# --- the forward gates ---------------------------------------------------------------------------


def test_all_gates_activate_and_keep_the_lva_through_update_hold() -> None:
    progress = _live()
    assert progress.lva_at_start
    assert progress.lva_kept
    for index, gate in enumerate(GATE_ORDER[:-1]):
        progress = _apply_gate(progress, gate)
        assert progress.state is ReleaseState.HEALTH_WAIT
        assert progress.next_gate is GATE_ORDER[index + 1]
        assert progress.history == GATE_ORDER[: index + 1]
        assert progress.lva_kept
        assert progress.update_hold
        assert resume_path(progress) is ResumePath.WAIT
    progress = _apply_gate(progress, ReleaseGate.G8)
    assert progress.state is ReleaseState.ACTIVE
    assert progress.next_gate is None
    assert progress.history == GATE_ORDER
    assert progress.failed_gate is None
    assert progress.rollback_history == ()
    assert progress.lva_at_start
    assert progress.lva_kept
    assert progress.update_hold
    assert resume_path(progress) is ResumePath.PREDICATE


def test_first_passed_gate_enters_health_wait() -> None:
    progress = _apply_gate(begin_activation(_facts()), ReleaseGate.G1)
    assert progress.state is ReleaseState.HEALTH_WAIT
    assert progress.next_gate is ReleaseGate.G2
    assert progress.history == (ReleaseGate.G1,)


def test_wrong_gate_and_closed_states_are_refused() -> None:
    progress = begin_activation(_facts())
    with pytest.raises(ReleaseRefusalError, match=ReleaseRefusalCode.GATE_ORDER.value):
        _apply_gate(progress, ReleaseGate.G2)
    with pytest.raises(ReleaseRefusalError, match=ReleaseRefusalCode.GATE_ORDER.value):
        _apply_gate(progress, cast("Any", "G1"))
    rolling = _fail_forward_at(ReleaseGate.G4)
    with pytest.raises(ReleaseRefusalError, match=ReleaseRefusalCode.GATE_ORDER.value):
        _apply_gate(rolling, ReleaseGate.G5)
    closed = [
        _pass(progress, len(GATE_ORDER)),
        _pass(_fail_forward_at(ReleaseGate.G2), len(GATE_ORDER)),
        _fail_forward_at(ReleaseGate.G2, schema=False),
        _progress(ReleaseState.INSTALLED),
    ]
    for done in closed:
        with pytest.raises(ReleaseRefusalError, match=ReleaseRefusalCode.ACTIVATION_STATE.value):
            _apply_gate(done, ReleaseGate.G1)


def test_apply_gate_refuses_non_progress() -> None:
    with pytest.raises(TypeError, match="ReleaseProgress"):
        _apply_gate(cast("Any", object()), ReleaseGate.G1)


@pytest.mark.parametrize(
    ("changes", "error", "match"),
    [
        ({"passed": "false"}, TypeError, "passed must be a native bool"),
        ({"passed": 1}, TypeError, "passed must be a native bool"),
        ({"passed": None}, TypeError, "passed must be a native bool"),
        (
            {"previous_schema_supported": 0},
            TypeError,
            "previous_schema_supported must be a native bool",
        ),
        (
            {"previous_schema_supported": "true"},
            TypeError,
            "previous_schema_supported must be a native bool",
        ),
        ({"crashes_in_10m": -1}, ValueError, "crashes_in_10m"),
        ({"crashes_in_10m": True}, ValueError, "crashes_in_10m"),
        ({"crashes_in_10m": 1.0}, ValueError, "crashes_in_10m"),
    ],
)
@pytest.mark.parametrize("phase", ["forward", "rollback"])
def test_apply_gate_refuses_non_native_values(
    changes: dict[str, object], error: type[Exception], match: str, phase: str
) -> None:
    progress = _live() if phase == "forward" else _fail_forward_at(ReleaseGate.G3)
    assert progress.next_gate is ReleaseGate.G1
    kwargs: dict[str, object] = {
        "passed": True,
        "previous_schema_supported": True,
        "crashes_in_10m": 0,
        **changes,
    }
    with pytest.raises(error, match=match):
        apply_gate(progress, ReleaseGate.G1, **cast("Any", kwargs))


def test_three_crashes_in_ten_minutes_roll_back_but_two_do_not() -> None:
    before_g8 = _pass(_live(), len(GATE_ORDER) - 1)
    assert before_g8.next_gate is ReleaseGate.G8
    rolled = _apply_gate(before_g8, ReleaseGate.G8, crashes_in_10m=3)
    assert rolled.state is ReleaseState.ROLLING_BACK
    assert rolled.failed_gate is ReleaseGate.G8
    active = _apply_gate(before_g8, ReleaseGate.G8, crashes_in_10m=2)
    assert active.state is ReleaseState.ACTIVE
    before_g7 = _pass(_live(), len(GATE_ORDER) - 2)
    assert _apply_gate(before_g7, ReleaseGate.G7, crashes_in_10m=5).state is (
        ReleaseState.HEALTH_WAIT
    )


# --- rollback, then the same gates ----------------------------------------------------------------


@pytest.mark.parametrize(("failed_gate", "cause"), _CAUSES)
def test_every_failure_rolls_back_then_passes_the_same_gates(
    failed_gate: ReleaseGate, cause: str
) -> None:
    progress = _fail_forward_at(failed_gate, cause)
    assert progress.state is ReleaseState.ROLLING_BACK
    assert progress.next_gate is ReleaseGate.G1
    assert progress.failed_gate is failed_gate
    assert progress.history == GATE_ORDER[: GATE_ORDER.index(failed_gate)]
    assert progress.rollback_history == ()
    assert progress.lva_kept
    assert progress.update_hold
    assert resume_path(progress) is ResumePath.WAIT
    for index, gate in enumerate(GATE_ORDER):
        progress = _apply_gate(progress, gate)
        assert progress.rollback_history == GATE_ORDER[: index + 1]
        assert progress.history == GATE_ORDER[: GATE_ORDER.index(failed_gate)]
        if index < len(GATE_ORDER) - 1:
            assert progress.state is ReleaseState.ROLLING_BACK
            assert progress.next_gate is GATE_ORDER[index + 1]
            assert resume_path(progress) is ResumePath.WAIT
    assert progress.state is ReleaseState.ROLLED_BACK
    assert progress.next_gate is None
    assert progress.failed_gate is failed_gate
    assert progress.rollback_failed_gate is None
    assert progress.lva_at_start
    assert progress.lva_kept
    assert progress.update_hold
    assert resume_path(progress) is ResumePath.PREDICATE


@pytest.mark.parametrize(("failed_gate", "cause"), _CAUSES)
@pytest.mark.parametrize("schema_supported", [True, False])
def test_a_failed_rollback_gate_is_stuck_safe(
    failed_gate: ReleaseGate, cause: str, schema_supported: bool
) -> None:
    """The parent's own failure is STUCK_SAFE whatever the schema fact says."""
    rolling = _pass(_fail_forward_at(ReleaseGate.G5), GATE_ORDER.index(failed_gate))
    assert rolling.state is ReleaseState.ROLLING_BACK
    stuck = _fail(rolling, cause, schema=schema_supported)
    assert stuck.state is ReleaseState.STUCK_SAFE
    assert stuck.next_gate is None
    assert stuck.failed_gate is ReleaseGate.G5
    assert stuck.rollback_failed_gate is failed_gate
    assert stuck.rollback_history == GATE_ORDER[: GATE_ORDER.index(failed_gate)]
    assert stuck.lva_at_start
    assert stuck.update_hold
    assert resume_path(stuck) is ResumePath.HUMAN


def test_rollback_crash_limit_applies_only_at_g8() -> None:
    before_g8 = _pass(_fail_forward_at(ReleaseGate.G2), len(GATE_ORDER) - 1)
    assert before_g8.next_gate is ReleaseGate.G8
    assert _apply_gate(before_g8, ReleaseGate.G8, crashes_in_10m=2).state is (
        ReleaseState.ROLLED_BACK
    )
    assert _apply_gate(before_g8, ReleaseGate.G8, crashes_in_10m=3).state is (
        ReleaseState.STUCK_SAFE
    )
    before_g7 = _pass(_fail_forward_at(ReleaseGate.G2), len(GATE_ORDER) - 2)
    assert _apply_gate(before_g7, ReleaseGate.G7, crashes_in_10m=5).state is (
        ReleaseState.ROLLING_BACK
    )


@pytest.mark.parametrize(("failed_gate", "cause"), _CAUSES)
def test_schema_refusal_is_stuck_safe(failed_gate: ReleaseGate, cause: str) -> None:
    """A rollback across a schema the parent cannot read never starts; G8 crashes included."""
    stuck = _fail_forward_at(failed_gate, cause, schema=False)
    assert stuck.state is ReleaseState.STUCK_SAFE
    assert stuck.next_gate is None
    assert stuck.failed_gate is failed_gate
    assert stuck.history == GATE_ORDER[: GATE_ORDER.index(failed_gate)]
    assert stuck.rollback_history == ()
    assert stuck.rollback_failed_gate is None
    assert stuck.lva_at_start
    assert stuck.update_hold
    assert resume_path(stuck) is ResumePath.HUMAN


def test_schema_fact_is_ignored_by_a_passed_gate() -> None:
    progress = _apply_gate(_live(), ReleaseGate.G1, previous_schema_supported=False)
    assert progress.state is ReleaseState.HEALTH_WAIT


# --- resume paths and HUMAN-only stops -----------------------------------------------------------


def _started() -> dict[str, Callable[[], ReleaseProgress]]:
    return {
        "ACTIVATING": _live,
        "HEALTH_WAIT": lambda: _pass(_live(), 3),
        "ACTIVE": lambda: _pass(_live(), len(GATE_ORDER)),
        "ROLLING_BACK": lambda: _fail_forward_at(ReleaseGate.G6),
        "ROLLED_BACK": lambda: _pass(_fail_forward_at(ReleaseGate.G6), len(GATE_ORDER)),
        "STUCK_SAFE_SCHEMA": lambda: _fail_forward_at(ReleaseGate.G6, schema=False),
        "STUCK_SAFE_ROLLBACK": lambda: _fail(_pass(_fail_forward_at(ReleaseGate.G6), 2), "verdict"),
    }


_EXPECTED_PATH: Final = {
    "ACTIVATING": ResumePath.WAIT,
    "HEALTH_WAIT": ResumePath.WAIT,
    "ACTIVE": ResumePath.PREDICATE,
    "ROLLING_BACK": ResumePath.WAIT,
    "ROLLED_BACK": ResumePath.PREDICATE,
    "STUCK_SAFE_SCHEMA": ResumePath.HUMAN,
    "STUCK_SAFE_ROLLBACK": ResumePath.HUMAN,
}


@pytest.mark.parametrize("name", list(_EXPECTED_PATH))
def test_resume_path_by_outcome(name: str) -> None:
    progress = _started()[name]()
    assert progress.state.value == name.removesuffix("_SCHEMA").removesuffix("_ROLLBACK")
    assert not progress.human_stop
    assert resume_path(progress) is _EXPECTED_PATH[name]


def test_installed_has_nothing_to_resume() -> None:
    installed = _progress(ReleaseState.INSTALLED, lva_at_start=True)
    assert resume_path(installed) is ResumePath.WAIT
    with pytest.raises(ReleaseRefusalError, match=ReleaseRefusalCode.ACTIVATION_STATE.value):
        record_human_stop(installed)


@pytest.mark.parametrize("name", list(_EXPECTED_PATH))
def test_a_human_stop_during_activation_means_human(name: str) -> None:
    progress = _started()[name]()
    stopped = record_human_stop(progress)
    assert stopped.state is progress.state
    assert stopped.next_gate is progress.next_gate
    assert stopped.human_stop
    assert stopped.lva_at_start
    assert not stopped.lva_kept
    assert stopped.update_hold, "the hold stays on while the lva_ is voided"
    assert resume_path(stopped) is ResumePath.HUMAN
    assert record_human_stop(stopped) == stopped


def test_a_human_stop_survives_the_remaining_gates() -> None:
    stopped = record_human_stop(_pass(_live(), 2))
    active = _pass(stopped, len(GATE_ORDER) - 2)
    assert active.state is ReleaseState.ACTIVE
    assert active.human_stop
    assert resume_path(active) is ResumePath.HUMAN
    rolled = _pass(_fail(stopped, "verdict"), len(GATE_ORDER))
    assert rolled.state is ReleaseState.ROLLED_BACK
    assert rolled.human_stop
    assert resume_path(rolled) is ResumePath.HUMAN


def test_resume_helpers_refuse_non_progress() -> None:
    with pytest.raises(TypeError, match="ReleaseProgress"):
        resume_path(cast("Any", "ACTIVE"))
    with pytest.raises(TypeError, match="ReleaseProgress"):
        record_human_stop(cast("Any", None))


# --- brain-target releases -----------------------------------------------------------------------


def test_brain_release_bypasses_hold_and_preserves_disarm() -> None:
    progress = begin_activation(_facts(brain_release=True, brain_disarmed=True))
    assert progress.brain_release
    assert progress.brain_disarmed
    assert not progress.update_hold


def test_brain_release_keeps_lva_without_update_hold() -> None:
    progress = begin_activation(
        _facts(live_authorized=True, brain_release=True, brain_disarmed=True)
    )
    progress = _pass(progress, len(GATE_ORDER))
    assert progress.state is ReleaseState.ACTIVE
    assert progress.lva_kept
    assert not progress.update_hold
    assert progress.brain_disarmed
    assert resume_path(progress) is ResumePath.PREDICATE


# --- progress invariants -------------------------------------------------------------------------

_G = GATE_ORDER


@pytest.mark.parametrize(
    ("changes", "match"),
    [
        (
            {"state": ReleaseState.ACTIVE, "next_gate": ReleaseGate.G1, "history": _G},
            "terminal states have no next gate",
        ),
        ({"state": ReleaseState.ACTIVE, "history": _G[:7]}, "ACTIVE requires every gate passed"),
        ({"state": ReleaseState.INSTALLED, "history": _G[:1]}, "INSTALLED cannot have gate"),
        (
            {"state": ReleaseState.ACTIVATING, "next_gate": ReleaseGate.G2, "history": _G[:1]},
            "ACTIVATING cannot have gate history",
        ),
        (
            {"state": ReleaseState.HEALTH_WAIT, "next_gate": ReleaseGate.G1},
            "HEALTH_WAIT requires a passed gate",
        ),
        (
            {
                "state": ReleaseState.HEALTH_WAIT,
                "next_gate": ReleaseGate.G2,
                "history": (ReleaseGate.G2,),
            },
            "history must be an ordered gate prefix",
        ),
        (
            {"state": ReleaseState.HEALTH_WAIT, "next_gate": ReleaseGate.G3, "history": _G[:1]},
            "next_gate must follow the passed gates",
        ),
        (
            {"state": ReleaseState.HEALTH_WAIT, "next_gate": ReleaseGate.G8, "history": _G},
            "next_gate must follow the passed gates",
        ),
        ({"state": ReleaseState.ACTIVATING}, "next_gate must follow the passed gates"),
        (
            {"state": ReleaseState.ACTIVE, "history": _G, "failed_gate": ReleaseGate.G8},
            "failed_gate is only set after a gate failure",
        ),
        (
            {"state": ReleaseState.ROLLING_BACK, "next_gate": ReleaseGate.G1},
            "a rollback requires the failed gate",
        ),
        (
            {
                "state": ReleaseState.ROLLING_BACK,
                "next_gate": ReleaseGate.G1,
                "failed_gate": ReleaseGate.G3,
                "history": _G[:1],
            },
            "history must end just before the failed gate",
        ),
        (
            {
                "state": ReleaseState.ROLLING_BACK,
                "next_gate": ReleaseGate.G2,
                "failed_gate": ReleaseGate.G1,
            },
            "next_gate must follow the passed gates",
        ),
        (
            {
                "state": ReleaseState.ROLLING_BACK,
                "next_gate": ReleaseGate.G1,
                "failed_gate": ReleaseGate.G1,
                "rollback_failed_gate": ReleaseGate.G1,
            },
            "only STUCK_SAFE has a failed rollback gate",
        ),
        (
            {
                "state": ReleaseState.ROLLED_BACK,
                "failed_gate": ReleaseGate.G1,
                "rollback_history": _G[:7],
            },
            "ROLLED_BACK requires every rollback gate passed",
        ),
        (
            {
                "state": ReleaseState.ROLLED_BACK,
                "failed_gate": ReleaseGate.G1,
                "rollback_history": _G,
                "rollback_failed_gate": ReleaseGate.G8,
            },
            "only STUCK_SAFE has a failed rollback gate",
        ),
        (
            {
                "state": ReleaseState.STUCK_SAFE,
                "failed_gate": ReleaseGate.G1,
                "rollback_history": _G[:2],
            },
            "a schema refusal never starts the rollback gates",
        ),
        (
            {
                "state": ReleaseState.STUCK_SAFE,
                "failed_gate": ReleaseGate.G1,
                "rollback_history": _G[:1],
                "rollback_failed_gate": ReleaseGate.G3,
            },
            "rollback_history must end just before the failed rollback gate",
        ),
        (
            {
                "state": ReleaseState.STUCK_SAFE,
                "failed_gate": ReleaseGate.G1,
                "rollback_history": (ReleaseGate.G2,),
                "rollback_failed_gate": ReleaseGate.G3,
            },
            "rollback_history must be an ordered gate prefix",
        ),
        ({"state": ReleaseState.STUCK_SAFE}, "a rollback requires the failed gate"),
        (
            {"state": ReleaseState.ACTIVE, "history": _G, "rollback_history": _G[:1]},
            "rollback gates exist only after a gate failure",
        ),
        (
            {"state": ReleaseState.ACTIVE, "history": _G, "rollback_failed_gate": ReleaseGate.G1},
            "rollback gates exist only after a gate failure",
        ),
        (
            {
                "state": ReleaseState.ACTIVATING,
                "next_gate": ReleaseGate.G1,
                "brain_release": True,
            },
            "brain_disarmed is required after activation starts",
        ),
        (
            {
                "state": ReleaseState.ACTIVATING,
                "next_gate": ReleaseGate.G1,
                "lva_at_start": True,
            },
            "LIVE requires UPDATE_HOLD after activation starts",
        ),
    ],
)
def test_progress_invariants(changes: dict[str, object], match: str) -> None:
    with pytest.raises(ValueError, match=match):
        ReleaseProgress(**cast("Any", {**_BASE_PROGRESS, **changes}))


@pytest.mark.parametrize("name", list(_EXPECTED_PATH))
def test_update_hold_without_lva_at_start_is_refused(name: str) -> None:
    held = _started()[name]()
    assert held.update_hold
    with pytest.raises(ValueError, match="update_hold requires lva_at_start"):
        replace(held, lva_at_start=False)
    with pytest.raises(ValueError, match="update_hold requires lva_at_start"):
        _progress(ReleaseState.INSTALLED, update_hold=True)


@pytest.mark.parametrize(
    ("changes", "match"),
    [
        ({"state": "ACTIVE", "history": _G}, "state must be a ReleaseState"),
        ({"next_gate": "G1"}, "next_gate must be a ReleaseGate or None"),
        ({"failed_gate": "G1"}, "failed_gate must be a ReleaseGate or None"),
        ({"rollback_failed_gate": "G1"}, "rollback_failed_gate must be a ReleaseGate or None"),
        ({"history": list(_G[:1])}, "history and rollback_history must be tuples"),
        ({"history": ("G1",)}, "history must contain only ReleaseGate rows"),
        ({"rollback_history": ("G1",)}, "rollback_history must contain only ReleaseGate rows"),
        ({"lva_at_start": 1}, "lva_at_start must be a native bool"),
        ({"update_hold": "false"}, "update_hold must be a native bool"),
        ({"brain_release": 0}, "brain_release must be a native bool"),
        ({"brain_disarmed": None}, "brain_disarmed must be a native bool"),
        ({"human_stop": 1}, "human_stop must be a native bool"),
    ],
)
def test_progress_refuses_non_native_values(changes: dict[str, object], match: str) -> None:
    base = _pass(_live(), 1)
    with pytest.raises(TypeError, match=match):
        replace(base, **cast("Any", changes))


def test_installed_may_hold_lva_without_update_hold() -> None:
    installed = _progress(ReleaseState.INSTALLED, lva_at_start=True)
    assert installed.lva_kept
    assert not installed.update_hold


# --- purity --------------------------------------------------------------------------------------


def test_release_model_is_stdlib_only() -> None:
    path = PROJECT_ROOT / "src" / "trader_domain" / "release_model.py"
    tree = ast.parse(path.read_bytes(), filename=str(path))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".", 1)[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".", 1)[0])
    assert imported <= {"dataclasses", "enum", "types", "typing"}
    assert not any(
        isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "open"
        for node in ast.walk(tree)
    )


@pytest.mark.parametrize(
    "state",
    [
        "CANDIDATE",
        "JUDGED",
        "SHADOW",
        "WAITING_LIVE",
        "STAGED",
        "CANARY",
        "WATCH",
        "PROBATION",
        "LKG",
        "SUPERSEDED",
    ],
)
def test_si_vocabulary_never_constructs_fn31_activation_progress(state: str) -> None:
    with pytest.raises(ValueError, match="SI22 transition producer"):
        _progress(ReleaseState(state))


@pytest.mark.parametrize(
    "state",
    [
        "CANDIDATE",
        "JUDGED",
        "SHADOW",
        "WAITING_LIVE",
        "STAGED",
        "CANARY",
        "WATCH",
        "PROBATION",
        "LKG",
        "SUPERSEDED",
    ],
)
def test_si_vocabulary_cannot_replace_actual_activated_or_rollback_progress(state: str) -> None:
    active = _pass(_live(), len(GATE_ORDER))
    assert active.state is ReleaseState.ACTIVE
    with pytest.raises(ValueError, match="SI22 transition producer"):
        replace(active, state=ReleaseState(state), next_gate=None)
    assert active.state is ReleaseState.ACTIVE
    assert active.lva_kept
    assert resume_path(active) is ResumePath.PREDICATE
