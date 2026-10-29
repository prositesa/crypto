"""FN31 release activation and rollback contracts; no real release is activated."""

import ast
from dataclasses import replace
from typing import Any, cast

import pytest

from tests.conftest import PROJECT_ROOT
from trader_domain.release_model import (
    ReleaseFacts,
    ReleaseGate,
    ReleaseProgress,
    ReleaseRefusalCode,
    ReleaseRefusalError,
    ReleaseState,
    apply_gate,
    begin_activation,
)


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


def test_live_requires_update_hold_and_brain_requires_disarm() -> None:
    with pytest.raises(ReleaseRefusalError, match=ReleaseRefusalCode.UPDATE_HOLD_REQUIRED.value):
        begin_activation(ReleaseFacts(live_authorized=True))
    with pytest.raises(ReleaseRefusalError, match=ReleaseRefusalCode.BRAIN_ARMED.value):
        begin_activation(ReleaseFacts(brain_release=True))


@pytest.mark.parametrize(
    ("changes", "code"),
    [
        ({"order_unknown": True}, ReleaseRefusalCode.ORDER_IN_FLIGHT),
        ({"positions_verified": False}, ReleaseRefusalCode.UNPROTECTED),
        ({"snapshot_complete": False}, ReleaseRefusalCode.SNAPSHOT_REQUIRED),
        ({"disk_free_gib": 9}, ReleaseRefusalCode.DISK_LOW),
        ({"selfcheck_passed": False}, ReleaseRefusalCode.SELFCHECK_FAILED),
    ],
)
def test_precondition_refusals(changes: dict[str, object], code: ReleaseRefusalCode) -> None:
    with pytest.raises(ReleaseRefusalError, match=code.value):
        begin_activation(ReleaseFacts(**cast("Any", changes)))


def test_all_gates_activate_and_preserve_update_hold() -> None:
    progress = begin_activation(ReleaseFacts(live_authorized=True, update_hold=True))
    for gate in ReleaseGate:
        progress = _apply_gate(progress, gate)
    assert progress.state is ReleaseState.ACTIVE
    assert progress.next_gate is None
    assert progress.live_authorized
    assert progress.update_hold
    assert progress.history == tuple(ReleaseGate)


def test_wrong_gate_and_terminal_state_are_refused() -> None:
    progress = begin_activation(ReleaseFacts())
    with pytest.raises(ReleaseRefusalError, match=ReleaseRefusalCode.GATE_ORDER.value):
        _apply_gate(progress, ReleaseGate.G2)
    progress = replace(
        progress, state=ReleaseState.ACTIVE, next_gate=None, history=tuple(ReleaseGate)
    )
    with pytest.raises(ReleaseRefusalError, match=ReleaseRefusalCode.ACTIVATION_STATE.value):
        _apply_gate(progress, ReleaseGate.G1)


@pytest.mark.parametrize("failed_gate", list(ReleaseGate))
def test_every_gate_failure_rolls_back(failed_gate: ReleaseGate) -> None:
    progress = begin_activation(ReleaseFacts())
    for gate in ReleaseGate:
        if gate is failed_gate:
            progress = _apply_gate(progress, gate, passed=False)
            break
        progress = _apply_gate(progress, gate)
    assert progress.state is ReleaseState.ROLLED_BACK
    assert progress.next_gate is None


def test_schema_refusal_is_stuck_safe() -> None:
    progress = begin_activation(ReleaseFacts())
    progress = _apply_gate(progress, ReleaseGate.G1, passed=False, previous_schema_supported=False)
    assert progress.state is ReleaseState.STUCK_SAFE


def test_three_crashes_in_ten_minutes_roll_back_but_two_do_not() -> None:
    progress = begin_activation(ReleaseFacts())
    for gate in ReleaseGate:
        if gate is ReleaseGate.G8:
            break
        progress = _apply_gate(progress, gate)
    rolled = _apply_gate(progress, ReleaseGate.G8, crashes_in_10m=3)
    assert rolled.state is ReleaseState.ROLLED_BACK
    active = _apply_gate(progress, ReleaseGate.G8, crashes_in_10m=2)
    assert active.state is ReleaseState.ACTIVE


def test_brain_release_bypasses_hold_and_preserves_disarm() -> None:
    progress = begin_activation(ReleaseFacts(brain_release=True, brain_disarmed=True))
    assert progress.brain_release
    assert progress.brain_disarmed
    assert not progress.update_hold


def test_invalid_native_values_are_refused() -> None:
    with pytest.raises(ValueError, match="disk_free_gib"):
        ReleaseFacts(disk_free_gib=-1)
    with pytest.raises(TypeError, match="native bool"):
        ReleaseFacts(update_hold=1)  # type: ignore[arg-type]


def test_progress_cannot_have_terminal_next_gate() -> None:
    with pytest.raises(ValueError, match="terminal states"):
        ReleaseProgress(
            state=ReleaseState.ACTIVE,
            next_gate=ReleaseGate.G1,
            live_authorized=False,
            update_hold=False,
            brain_release=False,
            brain_disarmed=False,
        )


def test_progress_requires_ordered_history_and_disarmed_activation() -> None:
    with pytest.raises(ValueError, match="history"):
        ReleaseProgress(
            state=ReleaseState.ACTIVE,
            next_gate=None,
            live_authorized=False,
            update_hold=False,
            brain_release=False,
            brain_disarmed=False,
        )
    with pytest.raises(ValueError, match="brain_disarmed"):
        ReleaseProgress(
            state=ReleaseState.ACTIVATING,
            next_gate=ReleaseGate.G1,
            live_authorized=False,
            update_hold=False,
            brain_release=True,
            brain_disarmed=False,
        )
    with pytest.raises(ValueError, match="history"):
        ReleaseProgress(
            state=ReleaseState.HEALTH_WAIT,
            next_gate=ReleaseGate.G2,
            live_authorized=False,
            update_hold=False,
            brain_release=False,
            brain_disarmed=False,
        )


@pytest.mark.parametrize("failed_gate", list(ReleaseGate))
@pytest.mark.parametrize(
    ("schema_supported", "terminal"),
    [(True, ReleaseState.ROLLED_BACK), (False, ReleaseState.STUCK_SAFE)],
)
def test_update_hold_keeps_lva_through_rollback_and_stuck_safe(
    failed_gate: ReleaseGate, schema_supported: bool, terminal: ReleaseState
) -> None:
    progress = begin_activation(ReleaseFacts(live_authorized=True, update_hold=True))
    assert progress.live_authorized
    for gate in ReleaseGate:
        if gate is failed_gate:
            progress = _apply_gate(
                progress, gate, passed=False, previous_schema_supported=schema_supported
            )
            break
        progress = _apply_gate(progress, gate)
        assert progress.live_authorized
        assert progress.update_hold
    assert progress.state is terminal
    assert progress.live_authorized
    assert progress.update_hold


def test_update_hold_without_lva_is_refused() -> None:
    with pytest.raises(ValueError, match="update_hold requires live_authorized"):
        ReleaseFacts(update_hold=True)
    for state, next_gate, history in (
        (ReleaseState.ACTIVATING, ReleaseGate.G1, ()),
        (ReleaseState.ACTIVE, None, tuple(ReleaseGate)),
        (ReleaseState.ROLLED_BACK, None, ()),
        (ReleaseState.STUCK_SAFE, None, ()),
    ):
        with pytest.raises(ValueError, match="update_hold requires live_authorized"):
            ReleaseProgress(
                state=state,
                next_gate=next_gate,
                live_authorized=False,
                update_hold=True,
                brain_release=False,
                brain_disarmed=False,
                history=history,
            )


def test_progress_refuses_live_running_activation() -> None:
    with pytest.raises(ValueError, match="UPDATE_HOLD"):
        ReleaseProgress(
            state=ReleaseState.ACTIVATING,
            next_gate=ReleaseGate.G1,
            live_authorized=True,
            update_hold=False,
            brain_release=False,
            brain_disarmed=False,
        )
    installed = ReleaseProgress(
        state=ReleaseState.INSTALLED,
        next_gate=None,
        live_authorized=True,
        update_hold=False,
        brain_release=False,
        brain_disarmed=False,
    )
    assert installed.live_authorized


def test_brain_release_keeps_lva_without_update_hold() -> None:
    progress = begin_activation(
        ReleaseFacts(live_authorized=True, brain_release=True, brain_disarmed=True)
    )
    for gate in ReleaseGate:
        progress = _apply_gate(progress, gate)
    assert progress.state is ReleaseState.ACTIVE
    assert progress.live_authorized
    assert not progress.update_hold
    assert progress.brain_disarmed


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
