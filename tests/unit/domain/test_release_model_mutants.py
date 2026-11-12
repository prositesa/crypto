"""FN31 plan mutations of release_model as source mutants (P17 PLAN FN31 Mutations, V20).

Every control takes the module under test and runs its subject on concrete ReleaseFacts and
ReleaseProgress values, so the same control runs on the real module and on an in-memory mutant of
its source (lesson 81); each mutant must turn its control RED.

The FN31 mutations covered here: activate with LIVE RUNNING, a rollback across the schema, the lva_
voided by UPDATE_HOLD, plus the preconditions and the HX3/C9 resume paths. The fourth FN31 mutation,
skip G5, is the "skip G5" and "skip G5 (fact)" rows of tests/unit/domain/test_release_gates.py and
is not repeated here. G0, the sbgk stage, the G8 refinement for SI releases, the si peer, staged
START and pending/tries (P17 AMENDMENT 3) are deferred to SI22 by release_model.py and not mutated.
"""

import ast
import re
from collections.abc import Callable
from dataclasses import replace
from types import ModuleType
from typing import Any, Final, NamedTuple

import pytest

import trader_domain.release_model as real
from tests.conftest import PROJECT_ROOT

_SOURCE: Final = PROJECT_ROOT / "src" / "trader_domain" / "release_model.py"
# FN31 has eight gates, G1-G8; G0 comes with SI22 and this literal must change with it.
_GATES: Final = 8
# Every fact at its passing value; disk_free_gib is the literal 10 GiB of FN31.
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
# One letter per gate of a plan: (passed, previous_schema_supported, crashes_in_10m).
# Three crashes in ten minutes is the FN31 G8 rollback limit; it fails only G8.
_STEP: Final[dict[str, tuple[bool, bool, int]]] = {
    "p": (True, True, 0),
    "f": (False, True, 0),
    "s": (False, False, 0),
    "c": (True, True, 3),
    "d": (True, False, 3),
}
_STARTED: Final = frozenset(
    {"ACTIVATING", "HEALTH_WAIT", "ACTIVE", "ROLLING_BACK", "ROLLED_BACK", "STUCK_SAFE"}
)
_LIVE_NEEDS_HOLD: Final = "LIVE requires UPDATE_HOLD after activation starts"
_HOLD_NEEDS_LVA: Final = "update_hold requires lva_at_start: UPDATE_HOLD is entered from LIVE"


def _plans() -> tuple[tuple[str, str], ...]:
    """Every way a LIVE activation ends, as (plan, final state)."""
    plans = [
        ("p" * _GATES, "ACTIVE"),
        ("p" * (_GATES - 1) + "c" + "p" * _GATES, "ROLLED_BACK"),
        ("p" * (_GATES - 1) + "d", "STUCK_SAFE"),
    ]
    for index in range(_GATES):
        head = "p" * index
        plans += [(head + "s", "STUCK_SAFE"), (head + "f" + "p" * _GATES, "ROLLED_BACK")]
        plans += [(head + "f" + "p" * parent + "f", "STUCK_SAFE") for parent in range(_GATES)]
    return tuple(plans)


_PLANS: Final = _plans()
# One trail per ending; together they reach every started state.
_SAMPLE_PLANS: Final = ("p" * _GATES, "pppf" + "p" * _GATES, "ppps", "pppfppf")


# --- helpers: they run the module under test, never a stand-in ------------------------------------


def _facts(m: Any, **changes: object) -> Any:
    return m.ReleaseFacts(**{**_PASSING, **changes})


def _held(m: Any) -> Any:
    """LIVE under UPDATE_HOLD (C9): the only LIVE activation of a core release FN31 allows."""
    return m.begin_activation(_facts(m, live_authorized=True, update_hold=True))


def _run(m: Any, progress: Any, plan: str) -> list[Any]:
    """Apply one gate per plan letter from ``progress``; every progress it passes through."""
    trail: list[Any] = []
    for letter in plan:
        passed, schema, crashes = _STEP[letter]
        progress = m.apply_gate(
            progress,
            progress.next_gate,
            passed=passed,
            previous_schema_supported=schema,
            crashes_in_10m=crashes,
        )
        trail.append(progress)
    return trail


def _trail(m: Any, plan: str) -> list[Any]:
    start = _held(m)
    return [start, *_run(m, start, plan)]


def _held_states(m: Any) -> list[Any]:
    states = [progress for plan in _SAMPLE_PLANS for progress in _trail(m, plan)]
    assert {progress.state.value for progress in states} == _STARTED
    return states


def _value_error(call: Callable[..., object], *args: object, **kwargs: object) -> Any:
    """Run ``call``; the ValueError it raised (a ReleaseRefusalError is one), else None."""
    try:
        call(*args, **kwargs)
    except ValueError as error:
        return error
    return None


def _refusal(m: Any, call: Callable[..., object], *args: object, **kwargs: object) -> Any:
    """The code of the refusal ``call`` raised; an invariant ValueError is not a refusal."""
    error = _value_error(call, *args, **kwargs)
    assert type(error) is m.ReleaseRefusalError, f"not a ReleaseRefusalError: {error!r}"
    return error.code


def _invariant(message: str, call: Callable[..., object], *args: object, **kwargs: object) -> None:
    """``call`` must raise exactly the plain ValueError of one ReleaseProgress invariant."""
    error = _value_error(call, *args, **kwargs)
    assert type(error) is ValueError, f"not the invariant ValueError: {error!r}"
    assert str(error) == message


# --- controls: each runs its subject on concrete facts and progress values ---------------------


_LIVE_RUNNING: Final[dict[str, object]] = {
    "live_authorized": True,
    "update_hold": False,
    "brain_release": False,
}
# UPDATE_HOLD_REQUIRED comes before the order, position, snapshot, disk and selfcheck refusals.
_LIVE_RUNNING_EXTRAS: Final[tuple[dict[str, object], ...]] = (
    {},
    {"brain_disarmed": True},
    {"order_in_flight": True},
    {"positions_verified": False},
    {"snapshot_complete": False},
    {"disk_free_gib": 0},
    {"selfcheck_passed": False},
)


def control_live_running_activation_is_refused(m: Any) -> None:
    """(a) LIVE RUNNING never activates: LIVE enters UPDATE_HOLD first (C9)."""
    for extra in _LIVE_RUNNING_EXTRAS:
        code = _refusal(m, m.begin_activation, _facts(m, **_LIVE_RUNNING, **extra))
        assert code is m.ReleaseRefusalCode.UPDATE_HOLD_REQUIRED, extra
    held = _held(m)
    assert held.state is m.ReleaseState.ACTIVATING
    assert held.lva_at_start is True
    assert held.update_hold is True
    # A brain-target release needs disarm, not UPDATE_HOLD (FN31).
    brain = m.begin_activation(
        _facts(m, live_authorized=True, brain_release=True, brain_disarmed=True)
    )
    assert brain.state is m.ReleaseState.ACTIVATING
    assert brain.lva_at_start is True
    assert brain.update_hold is False


def control_live_running_progress_is_refused(m: Any) -> None:
    """(a) No started activation can drop UPDATE_HOLD while LIVE; INSTALLED may hold the lva_."""
    for progress in _held_states(m):
        _invariant(_LIVE_NEEDS_HOLD, replace, progress, update_hold=False)
    installed = m.ReleaseProgress(
        state=m.ReleaseState.INSTALLED,
        next_gate=None,
        lva_at_start=True,
        update_hold=False,
        brain_release=False,
        brain_disarmed=False,
    )
    assert installed.lva_kept is True


def control_schema_refusal_is_stuck_safe(m: Any) -> None:
    """(b) A failure the parent's schema cannot follow is STUCK_SAFE; no rollback is attempted."""
    cases = [("p" * index + "s", index) for index in range(_GATES)]
    cases.append(("p" * (_GATES - 1) + "d", _GATES - 1))
    for plan, index in cases:
        stuck = _trail(m, plan)[-1]
        assert stuck.state is m.ReleaseState.STUCK_SAFE
        assert stuck.failed_gate is m.GATE_ORDER[index]
        assert stuck.next_gate is None
        assert stuck.history == m.GATE_ORDER[:index]
        assert stuck.rollback_history == ()
        assert stuck.rollback_failed_gate is None
        code = _refusal(
            m,
            m.apply_gate,
            stuck,
            m.GATE_ORDER[0],
            passed=True,
            previous_schema_supported=True,
            crashes_in_10m=0,
        )
        assert code is m.ReleaseRefusalCode.ACTIVATION_STATE
        # The same failure with the schema supported switches back to the parent's G1.
        supported = plan[:-1] + {"s": "f", "d": "c"}[plan[-1]]
        rolling = _trail(m, supported)[-1]
        assert rolling.state is m.ReleaseState.ROLLING_BACK
        assert rolling.next_gate is m.GATE_ORDER[0]
        assert rolling.failed_gate is m.GATE_ORDER[index]


def control_update_hold_keeps_the_lva(m: Any) -> None:
    """(c) Under UPDATE_HOLD the lva_ read at the start survives every gate and every ending."""
    for plan, final in _PLANS:
        trail = _trail(m, plan)
        for progress in trail:
            assert progress.lva_at_start is True, plan
            assert progress.lva_kept is True, plan
            assert progress.update_hold is True, plan
            assert progress.human_stop is False, plan
        assert trail[-1].state is m.ReleaseState[final], plan


def control_update_hold_never_voids_the_lva(m: Any) -> None:
    """(c) A started activation under UPDATE_HOLD cannot lose its lva_ snapshot."""
    for progress in _held_states(m):
        _invariant(_HOLD_NEEDS_LVA, replace, progress, lva_at_start=False)


_PRECONDITIONS: Final[tuple[tuple[dict[str, object], str], ...]] = (
    ({"order_in_flight": True}, "ORDER_IN_FLIGHT"),
    ({"positions_verified": False}, "UNPROTECTED"),
    ({"snapshot_complete": False}, "SNAPSHOT_REQUIRED"),
    ({"disk_free_gib": 9}, "DISK_LOW"),
    ({"disk_free_gib": 0}, "DISK_LOW"),
    ({"selfcheck_passed": False}, "SELFCHECK_FAILED"),
)
_KINDS: Final[tuple[dict[str, object], ...]] = (
    {},
    {"live_authorized": True, "update_hold": True},
    {"brain_release": True, "brain_disarmed": True},
)


def control_precondition_refusals(m: Any) -> None:
    """(d) Each FN31 precondition refuses with its exact code; exactly 10 GiB passes."""
    for kind in _KINDS:
        for changes, name in _PRECONDITIONS:
            code = _refusal(m, m.begin_activation, _facts(m, **kind, **changes))
            assert code is m.ReleaseRefusalCode[name], (kind, changes)
        started = m.begin_activation(_facts(m, **kind, disk_free_gib=10))
        assert started.state is m.ReleaseState.ACTIVATING
        assert started.next_gate is m.GATE_ORDER[0]


def _stopped_endings(passed: int) -> tuple[tuple[str, str], ...]:
    if passed == _GATES:
        return (("", "ACTIVE"),)
    return (
        ("p" * (_GATES - passed), "ACTIVE"),
        ("f" + "p" * _GATES, "ROLLED_BACK"),
        ("s", "STUCK_SAFE"),
        ("ff", "STUCK_SAFE"),
    )


def _assert_stopped(m: Any, progress: Any) -> None:
    assert progress.human_stop is True
    assert progress.lva_at_start is True
    assert progress.lva_kept is False
    assert progress.update_hold is True, "the hold stays on and is never a way back"
    assert m.resume_path(progress) is m.ResumePath.HUMAN


def control_human_stop_means_human(m: Any) -> None:
    """(e) HX3: after a HUMAN-only stop UPDATE_HOLD never resumes; every ending needs him."""
    for passed in range(_GATES + 1):
        before = _trail(m, "p" * passed)[-1]
        assert before.human_stop is False
        stopped = m.record_human_stop(before)
        assert stopped.state is before.state
        assert stopped.next_gate is before.next_gate
        for ending, final in _stopped_endings(passed):
            trail = [stopped, *_run(m, stopped, ending)]
            for progress in trail:
                _assert_stopped(m, progress)
            assert trail[-1].state is m.ReleaseState[final], (passed, ending)


_OUTCOMES: Final = (
    ("p" * _GATES, "ACTIVE", "PREDICATE"),
    ("f" + "p" * _GATES, "ROLLED_BACK", "PREDICATE"),
    ("p" * (_GATES - 1) + "c" + "p" * _GATES, "ROLLED_BACK", "PREDICATE"),
    ("s", "STUCK_SAFE", "HUMAN"),
    ("p" * (_GATES - 1) + "d", "STUCK_SAFE", "HUMAN"),
    ("ff", "STUCK_SAFE", "HUMAN"),
    ("f" + "p" * (_GATES - 1) + "f", "STUCK_SAFE", "HUMAN"),
)


def control_resume_path_by_outcome(m: Any) -> None:
    """(e) C9 without a stop: ACTIVE and ROLLED_BACK through the predicate, STUCK_SAFE him."""
    for plan, final, path in _OUTCOMES:
        *flight, last = _trail(m, plan)
        assert last.state is m.ReleaseState[final], plan
        assert last.human_stop is False
        assert m.resume_path(last) is m.ResumePath[path], plan
        for progress in flight:
            assert m.resume_path(progress) is m.ResumePath.WAIT, plan


_CONTROLS: Final[tuple[Callable[[Any], None], ...]] = (
    control_live_running_activation_is_refused,
    control_live_running_progress_is_refused,
    control_schema_refusal_is_stuck_safe,
    control_update_hold_keeps_the_lva,
    control_update_hold_never_voids_the_lva,
    control_precondition_refusals,
    control_human_stop_means_human,
    control_resume_path_by_outcome,
)


@pytest.mark.parametrize("control", _CONTROLS, ids=lambda control: control.__name__)
def test_control_on_the_real_module(control: Callable[[Any], None]) -> None:
    control(real)


# --- mutants: one guard changed, its control must go RED -----------------------------------------

type _Edit = tuple[str, str]


class _Mutant(NamedTuple):
    name: str
    edits: tuple[_Edit, ...]
    control: Callable[[Any], None]
    red: type[BaseException]
    match: str | None = None


def _insert(old: str, extra: str) -> _Edit:
    """``old`` with one more keyword argument before its closing comma, parenthesis or line end."""
    for end in (",\n", ")", "\n"):
        if old.endswith(end):
            return old, f"{old.removesuffix(end)}, {extra}{end}"
    raise AssertionError(old)


# Lesson 46: ReleaseProgress._validate_live_hold overlaps begin_activation and the transitions.
_NO_BEGIN_HOLD_CHECK: Final = (
    "if not facts.brain_release and facts.live_authorized and not facts.update_hold:\n",
    "if False:\n",
)
_NO_LIVE_INVARIANT: Final = (f'raise ValueError("{_LIVE_NEEDS_HOLD}")\n', "pass\n")
_BEGIN_VOIDS_LVA: Final = (
    "lva_at_start=facts.live_authorized,\n",
    "lva_at_start=facts.live_authorized and not facts.update_hold,\n",
)
_NO_HOLD_INVARIANT: Final = ("if self.update_hold and not self.lva_at_start:\n", "if False:\n")
_RECORD_STOP: Final = "return replace(progress, human_stop=True)\n"
_RESUME_HUMAN: Final = "if progress.human_stop or progress.state is ReleaseState.STUCK_SAFE:\n"
_RESUME_PREDICATE: Final = "if progress.state in (ReleaseState.ACTIVE, ReleaseState.ROLLED_BACK):\n"
_DISK_CHECK: Final = "if facts.disk_free_gib < DISK_FREE_MIN_GIB:\n"
_SCHEMA_CHECK: Final = "if not previous_schema_supported:\n"
# Every transition that builds a progress after activation started: (where, exact source).
_TRANSITIONS: Final = (
    ("a passed gate", "state=ReleaseState.HEALTH_WAIT,\n"),
    ("ACTIVE", "state=ReleaseState.ACTIVE, next_gate=None, history=history)"),
    ("the switch back to the parent", "state=ReleaseState.ROLLING_BACK,\n"),
    ("the schema STUCK_SAFE", "state=ReleaseState.STUCK_SAFE, next_gate=None, failed_gate=gate\n"),
    ("a passed parent gate", "next_gate=GATE_ORDER[len(rollback_history)],\n"),
    ("ROLLED_BACK", "state=ReleaseState.ROLLED_BACK,\n"),
    ("the parent's STUCK_SAFE", "rollback_failed_gate=gate,\n"),
)
_LIVE_REFUSED: Final = f"^{re.escape(_LIVE_NEEDS_HOLD)}$"
_HOLD_REFUSED: Final = f"^{re.escape(_HOLD_NEEDS_LVA)}$"

_LIVE_RUNNING_MUTANTS: Final = (
    # Bites only because the control asserts the exact type: without the begin_activation check
    # the LIVE invariant still refuses, but with a plain ValueError, not UPDATE_HOLD_REQUIRED.
    _Mutant(
        "activate with LIVE RUNNING: begin_activation check removed",
        (_NO_BEGIN_HOLD_CHECK,),
        control_live_running_activation_is_refused,
        AssertionError,
    ),
    _Mutant(
        "activate with LIVE RUNNING: begin_activation check and LIVE invariant removed",
        (_NO_BEGIN_HOLD_CHECK, _NO_LIVE_INVARIANT),
        control_live_running_activation_is_refused,
        AssertionError,
    ),
    # Equivalent for control_live_running_activation_is_refused (see _EQUIVALENT).
    _Mutant(
        "LIVE invariant removed",
        (_NO_LIVE_INVARIANT,),
        control_live_running_progress_is_refused,
        AssertionError,
    ),
    _Mutant(
        "LIVE refused even while INSTALLED",
        (
            (
                "self.state is not ReleaseState.INSTALLED\n            and self.lva_at_start\n",
                "self.lva_at_start\n",
            ),
        ),
        control_live_running_progress_is_refused,
        ValueError,
        _LIVE_REFUSED,
    ),
)
_SCHEMA_MUTANTS: Final = (
    _Mutant(
        "a rollback across the schema",
        ((_SCHEMA_CHECK, "if False:\n"),),
        control_schema_refusal_is_stuck_safe,
        AssertionError,
    ),
    _Mutant(
        "every failure is STUCK_SAFE, no rollback",
        ((_SCHEMA_CHECK, "if True:\n"),),
        control_schema_refusal_is_stuck_safe,
        AssertionError,
    ),
    _Mutant(
        "a STUCK_SAFE activation takes the parent's gates",
        (("if progress.state not in _GATED_STATES:\n", "if False:\n"),),
        control_schema_refusal_is_stuck_safe,
        AssertionError,
    ),
)
# The lva_ voided by UPDATE_HOLD, at the start and at every transition. Each single mutant goes RED
# through the overlapping invariant (a ValueError); with that invariant removed too, the control's
# own assertion goes RED (lesson 46).
_LVA_MUTANTS: Final = (
    _Mutant(
        "lva_ voided by UPDATE_HOLD at activation start",
        (_BEGIN_VOIDS_LVA,),
        control_update_hold_keeps_the_lva,
        ValueError,
        _HOLD_REFUSED,
    ),
    _Mutant(
        "lva_ voided by UPDATE_HOLD at activation start, invariant removed",
        (_BEGIN_VOIDS_LVA, _NO_HOLD_INVARIANT),
        control_update_hold_keeps_the_lva,
        AssertionError,
    ),
    _Mutant(
        "lva_kept voided by UPDATE_HOLD",
        (
            (
                "return self.lva_at_start and not self.human_stop\n",
                "return self.lva_at_start and not self.human_stop and not self.update_hold\n",
            ),
        ),
        control_update_hold_keeps_the_lva,
        AssertionError,
    ),
    *(
        _Mutant(
            f"lva_ voided by UPDATE_HOLD at {where}",
            (_insert(old, "lva_at_start=False"),),
            control_update_hold_keeps_the_lva,
            ValueError,
            _HOLD_REFUSED,
        )
        for where, old in _TRANSITIONS
    ),
    *(
        _Mutant(
            f"lva_ voided by UPDATE_HOLD at {where}, invariant removed",
            (_insert(old, "lva_at_start=False"), _NO_HOLD_INVARIANT),
            control_update_hold_keeps_the_lva,
            AssertionError,
        )
        for where, old in _TRANSITIONS
    ),
    # Equivalent for control_update_hold_keeps_the_lva (see _EQUIVALENT).
    _Mutant(
        "update_hold-without-lva invariant removed",
        (_NO_HOLD_INVARIANT,),
        control_update_hold_never_voids_the_lva,
        AssertionError,
    ),
)
_PRECONDITION_MUTANTS: Final = (
    _Mutant(
        "order in flight tolerated",
        (("if facts.order_in_flight:\n", "if False:\n"),),
        control_precondition_refusals,
        AssertionError,
    ),
    _Mutant(
        "unprotected position tolerated",
        (("if not facts.positions_verified:\n", "if False:\n"),),
        control_precondition_refusals,
        AssertionError,
    ),
    _Mutant(
        "no fresh snapshot tolerated",
        (("if not facts.snapshot_complete:\n", "if False:\n"),),
        control_precondition_refusals,
        AssertionError,
    ),
    _Mutant(
        "exactly 10 GiB refused",
        ((_DISK_CHECK, "if facts.disk_free_gib <= DISK_FREE_MIN_GIB:\n"),),
        control_precondition_refusals,
        ValueError,
        r"^DISK_LOW$",
    ),
    _Mutant(
        "9 GiB tolerated",
        ((_DISK_CHECK, "if facts.disk_free_gib < DISK_FREE_MIN_GIB - 1:\n"),),
        control_precondition_refusals,
        AssertionError,
    ),
    _Mutant(
        "disk floor lowered to 9 GiB",
        (("DISK_FREE_MIN_GIB: Final = 10\n", "DISK_FREE_MIN_GIB: Final = 9\n"),),
        control_precondition_refusals,
        AssertionError,
    ),
    _Mutant(
        "failed selfcheck tolerated",
        (("if not facts.selfcheck_passed:\n", "if False:\n"),),
        control_precondition_refusals,
        AssertionError,
    ),
    _Mutant(
        "snapshot refusal under another code",
        (
            (
                "raise ReleaseRefusalError(ReleaseRefusalCode.SNAPSHOT_REQUIRED)\n",
                "raise ReleaseRefusalError(ReleaseRefusalCode.UNPROTECTED)\n",
            ),
        ),
        control_precondition_refusals,
        AssertionError,
    ),
)
_RESUME_MUTANTS: Final = (
    _Mutant(
        "a HUMAN-only stop ignored",
        ((_RESUME_HUMAN, "if progress.state is ReleaseState.STUCK_SAFE:\n"),),
        control_human_stop_means_human,
        AssertionError,
    ),
    _Mutant(
        "UPDATE_HOLD resumes after a HUMAN-only stop (HX3)",
        (
            (
                _RESUME_HUMAN,
                (
                    "if (progress.human_stop and not progress.update_hold)"
                    " or progress.state is ReleaseState.STUCK_SAFE:\n"
                ),
            ),
        ),
        control_human_stop_means_human,
        AssertionError,
    ),
    _Mutant(
        "a HUMAN-only stop not recorded",
        ((_RECORD_STOP, "return progress\n"),),
        control_human_stop_means_human,
        AssertionError,
    ),
    # Dropping the hold at the stop goes RED through the LIVE invariant first (lesson 46).
    _Mutant(
        "UPDATE_HOLD dropped at a HUMAN-only stop",
        ((_RECORD_STOP, "return replace(progress, human_stop=True, update_hold=False)\n"),),
        control_human_stop_means_human,
        ValueError,
        _LIVE_REFUSED,
    ),
    _Mutant(
        "UPDATE_HOLD dropped at a HUMAN-only stop, LIVE invariant removed",
        (
            (_RECORD_STOP, "return replace(progress, human_stop=True, update_hold=False)\n"),
            _NO_LIVE_INVARIANT,
        ),
        control_human_stop_means_human,
        AssertionError,
    ),
    *(
        _Mutant(
            f"HUMAN-only stop cleared at {where}",
            (_insert(old, "human_stop=False"),),
            control_human_stop_means_human,
            AssertionError,
        )
        for where, old in _TRANSITIONS
    ),
    _Mutant(
        "STUCK_SAFE resumes without him (C9)",
        ((_RESUME_HUMAN, "if progress.human_stop:\n"),),
        control_resume_path_by_outcome,
        AssertionError,
    ),
    _Mutant(
        "ROLLED_BACK never reaches the predicate",
        ((_RESUME_PREDICATE, "if progress.state is ReleaseState.ACTIVE:\n"),),
        control_resume_path_by_outcome,
        AssertionError,
    ),
    _Mutant(
        "ACTIVE never reaches the predicate",
        ((_RESUME_PREDICATE, "if progress.state is ReleaseState.ROLLED_BACK:\n"),),
        control_resume_path_by_outcome,
        AssertionError,
    ),
    _Mutant(
        "an unfinished activation resumes",
        (("return ResumePath.WAIT\n", "return ResumePath.PREDICATE\n"),),
        control_resume_path_by_outcome,
        AssertionError,
    ),
)
_MUTANTS: Final = (
    *_LIVE_RUNNING_MUTANTS,
    *_SCHEMA_MUTANTS,
    *_LVA_MUTANTS,
    *_PRECONDITION_MUTANTS,
    *_RESUME_MUTANTS,
)


class _Equivalent(NamedTuple):
    name: str
    edits: tuple[_Edit, ...]
    survives: Callable[[Any], None]
    killed_by: Callable[[Any], None]


# Lesson 46: single mutants of an overlapping guard that one control cannot see. Reason (from the
# source; test_equivalent_single_mutant_is_killed_by_another_control measures it on Linux):
# - LIVE invariant removed: begin_activation refuses UPDATE_HOLD_REQUIRED before it builds a
#   ReleaseProgress, so the activation control never reaches the removed raise.
# - update_hold-without-lva invariant removed: begin_activation copies lva_at_start from
#   live_authorized and no transition writes it, so the walk never builds a held progress without
#   the lva_. Both stay mutants: the direct invariant control kills each one.
_EQUIVALENT: Final = (
    _Equivalent(
        "LIVE invariant removed",
        (_NO_LIVE_INVARIANT,),
        control_live_running_activation_is_refused,
        control_live_running_progress_is_refused,
    ),
    _Equivalent(
        "update_hold-without-lva invariant removed",
        (_NO_HOLD_INVARIANT,),
        control_update_hold_keeps_the_lva,
        control_update_hold_never_voids_the_lva,
    ),
)


def _mutated_source(edits: tuple[_Edit, ...]) -> str:
    original = _SOURCE.read_text(encoding="utf-8")
    source = original
    for old, new in edits:
        assert original.count(old) == 1, old
        assert source.count(old) == 1, old
        source = source.replace(old, new)
    return source


def _mutant(edits: tuple[_Edit, ...]) -> ModuleType:
    module = ModuleType("release_model_mutant")
    code = compile(_mutated_source(edits), str(_SOURCE), "exec")
    exec(code, module.__dict__)  # noqa: S102 - the in-memory mutant
    return module


@pytest.mark.parametrize("mutant", _MUTANTS, ids=[mutant.name for mutant in _MUTANTS])
def test_mutant_turns_its_control_red(mutant: _Mutant) -> None:
    mutant.control(real)
    module = _mutant(mutant.edits)
    with pytest.raises(mutant.red, match=mutant.match):
        mutant.control(module)


def test_unmutated_copy_passes_every_control() -> None:
    """The mutant loader itself changes nothing: an identical copy is GREEN on every control."""
    copy = _mutant((("def resume_path(", "def resume_path("),))
    assert copy is not real
    for control in _CONTROLS:
        control(copy)


@pytest.mark.parametrize(
    "equivalent", _EQUIVALENT, ids=[equivalent.name for equivalent in _EQUIVALENT]
)
def test_equivalent_single_mutant_is_killed_by_another_control(equivalent: _Equivalent) -> None:
    assert (
        _Mutant(equivalent.name, equivalent.edits, equivalent.killed_by, AssertionError) in _MUTANTS
    )
    module = _mutant(equivalent.edits)
    equivalent.survives(module)
    with pytest.raises(AssertionError):
        equivalent.killed_by(module)


# --- static facts of the table ------------------------------------------------------------------


def test_every_control_has_a_mutant() -> None:
    assert {mutant.control for mutant in _MUTANTS} == set(_CONTROLS)
    assert len({mutant.name for mutant in _MUTANTS}) == len(_MUTANTS)


def test_every_mutant_changes_the_source_and_parses() -> None:
    original = _SOURCE.read_text(encoding="utf-8")
    seen: set[str] = set()
    for mutant in _MUTANTS:
        source = _mutated_source(mutant.edits)
        assert source != original, mutant.name
        assert source not in seen, mutant.name
        seen.add(source)
        ast.parse(source, filename=str(_SOURCE))


def test_plans_cover_every_gate_and_ending() -> None:
    assert len(real.GATE_ORDER) == _GATES
    assert {final for _, final in _PLANS} == {"ACTIVE", "ROLLED_BACK", "STUCK_SAFE"}
    assert len(set(_PLANS)) == len(_PLANS)
