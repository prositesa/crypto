"""FN31 plan mutations of release_model as source mutants (P17 PLAN FN31 Mutations, V20).

Every control takes the module under test and runs its subject on concrete ReleaseFacts and
ReleaseProgress values, so the same control runs on the real module and on an in-memory mutant of
its source (lesson 81); each mutant must turn its control RED.

Each mutant row names its kill: the exception type and a match on either the one assertion of its
control that fails (every assertion outside the test functions says its own _Says message) or the
exact ReleaseRefusalCode or invariant ValueError text. A kill that moves to another assertion of
the same control is a RED of the row. Before any mutant is built, the imported module and the
mutated source must be the same bytes and the same file (lesson 36): every Linux leg installs its
own tree editable and runs pytest in that tree (scripts/linux_gate.py INSTALL_COMMAND).

The FN31 mutations covered here: activate with LIVE RUNNING, a rollback across the schema, the lva_
voided by UPDATE_HOLD, plus the preconditions and the HX3/C9 resume paths. The begin_activation
refusals UPDATE_HOLD_REQUIRED, LVA_VOIDED and BRAIN_ARMED overlap a ReleaseProgress invariant each;
every pair is measured as single and combined mutants (lesson 46). The fourth FN31 mutation, skip
G5, is the "skip G5" and "skip G5 (fact)" rows of tests/unit/domain/test_release_gates.py and is
not repeated here. G0, the sbgk stage, the G8 refinement for SI releases, the si peer, staged START
and pending/tries (P17 AMENDMENT 3) are deferred to SI22 by release_model.py and not mutated.
"""

import ast
import re
from collections import Counter
from collections.abc import Callable
from dataclasses import replace
from enum import StrEnum, unique
from pathlib import Path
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
_BRAIN_NEEDS_DISARM: Final = "brain_disarmed is required after activation starts"


@unique
class _Says(StrEnum):
    """The message of every assertion outside the test functions. Each one is used by exactly one
    assert (test_every_assertion_says_its_own_message) and none is a prefix of another, so the
    match of a mutant row names the one assertion that kills it."""

    STATES_NOT_REACHED = "the sample plans miss a started state"
    NOT_A_REFUSAL = "not a ReleaseRefusalError"
    NOT_THE_INVARIANT = "not the invariant ValueError"
    ANOTHER_INVARIANT = "another invariant ValueError"
    SOURCE_BYTES = "the imported release_model is not the mutated source bytes"
    SOURCE_FILE = "the imported release_model is not the mutated source file"
    ANCHOR_IN_SOURCE = "a mutant anchor does not occur once in the source"
    ANCHOR_AFTER_EDITS = "a mutant anchor does not occur once after the earlier edits"
    KILL_TYPE = "the kill raised another exception type"
    LIVE_RUNNING_CODE = "(a) LIVE RUNNING refused under another code"
    HELD_STATE = "(a) LIVE under UPDATE_HOLD did not start G1"
    HELD_LVA = "(a) LIVE under UPDATE_HOLD lost the lva_"
    HELD_HOLD = "(a) LIVE under UPDATE_HOLD lost the hold"
    BRAIN_STATE = "(a) a disarmed brain release did not start G1"
    BRAIN_LVA = "(a) a disarmed brain release lost the lva_"
    BRAIN_HOLD = "(a) a disarmed brain release took UPDATE_HOLD"
    INSTALLED_LVA = "(a) INSTALLED did not keep the lva_"
    STUCK_STATE = "(b) the schema refusal is not STUCK_SAFE"
    STUCK_FAILED = "(b) STUCK_SAFE names another failed gate"
    STUCK_NEXT = "(b) STUCK_SAFE has a next gate"
    STUCK_HISTORY = "(b) STUCK_SAFE history does not end before the failed gate"
    STUCK_PARENT_PASSED = "(b) STUCK_SAFE passed parent gates"
    STUCK_PARENT_FAILED = "(b) STUCK_SAFE failed a parent gate"
    STUCK_CODE = "(b) STUCK_SAFE took a gate under another code"
    ROLLING_STATE = "(b) a supported schema did not switch back"
    ROLLING_NEXT = "(b) the switch back did not start the parent's G1"
    ROLLING_FAILED = "(b) the switch back names another failed gate"
    WALK_LVA = "(c) a gate lost the lva_ snapshot"
    WALK_KEPT = "(c) a gate voided the kept lva_"
    WALK_HOLD = "(c) a gate dropped UPDATE_HOLD"
    WALK_STOP = "(c) a gate recorded a HUMAN-only stop"
    WALK_END = "(c) the plan ended in another state"
    VOIDED_CODE = "(c) UPDATE_HOLD without the lva_ refused under another code"
    FLOOR_STATE = "(d) exactly 10 GiB did not start G1"
    FLOOR_NEXT = "(d) exactly 10 GiB started another gate"
    PRECONDITION_CODE = "(d) a precondition refused under another code"
    ARMED_CODE = "(d) an armed brain release refused under another code"
    STOP_BEFORE = "(e) the stop was there before it was recorded"
    STOP_STATE = "(e) recording the stop changed the state"
    STOP_NEXT = "(e) recording the stop changed the next gate"
    STOP_END = "(e) the stopped plan ended in another state"
    STOPPED_FLAG = "(e) the HUMAN-only stop was lost"
    STOPPED_LVA = "(e) the lva_ snapshot was lost after the stop"
    STOPPED_KEPT = "(e) the lva_ is still kept after the stop"
    STOPPED_HOLD = "(e) the hold was dropped after the stop, though it is never a way back"
    STOPPED_PATH = "(e) a stopped activation resumes without him"
    OUTCOME_STATE = "(e) the outcome plan ended in another state"
    OUTCOME_STOP = "(e) an outcome without a stop recorded one"
    OUTCOME_PATH = "(e) the outcome resumes on another path"
    FLIGHT_PATH = "(e) an unfinished activation does not wait"


def _said(says: _Says, detail: str | None = None) -> str:
    """The match of a kill by one assertion: its own message, and its exact detail when given.

    pytest's assertion rewriting puts its explanation on the line after the message.
    """
    if detail is None:
        return rf"^{re.escape(says)}(?::|\n|$)"
    return rf"^{re.escape(f'{says}: {detail}')}(?:\n|$)"


def _exact(text: str) -> str:
    """The match of a kill by an exception whose whole text is ``text``."""
    return f"^{re.escape(text)}$"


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


def _disarmed_brain(m: Any) -> Any:
    """A LIVE brain-target release, disarmed: it needs no UPDATE_HOLD (FN31)."""
    return m.begin_activation(
        _facts(m, live_authorized=True, brain_release=True, brain_disarmed=True)
    )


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


def _walk(m: Any, start: Any) -> list[Any]:
    """``start`` and every progress the sample plans take it through: every started state."""
    states = [start, *(progress for plan in _SAMPLE_PLANS for progress in _run(m, start, plan))]
    assert {progress.state.value for progress in states} == _STARTED, _Says.STATES_NOT_REACHED
    return states


def _held_states(m: Any) -> list[Any]:
    return _walk(m, _held(m))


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
    assert type(error) is m.ReleaseRefusalError, f"{_Says.NOT_A_REFUSAL}: {error!r}"
    return error.code


def _invariant(message: str, call: Callable[..., object], *args: object, **kwargs: object) -> None:
    """``call`` must raise exactly the plain ValueError of one ReleaseProgress invariant."""
    error = _value_error(call, *args, **kwargs)
    assert type(error) is ValueError, f"{_Says.NOT_THE_INVARIANT}: {error!r}"
    assert str(error) == message, f"{_Says.ANOTHER_INVARIANT}: {error!r}"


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
        assert code is m.ReleaseRefusalCode.UPDATE_HOLD_REQUIRED, (
            f"{_Says.LIVE_RUNNING_CODE}: {extra}"
        )
    held = _held(m)
    assert held.state is m.ReleaseState.ACTIVATING, _Says.HELD_STATE
    assert held.lva_at_start is True, _Says.HELD_LVA
    assert held.update_hold is True, _Says.HELD_HOLD
    # A brain-target release needs disarm, not UPDATE_HOLD (FN31).
    brain = _disarmed_brain(m)
    assert brain.state is m.ReleaseState.ACTIVATING, _Says.BRAIN_STATE
    assert brain.lva_at_start is True, _Says.BRAIN_LVA
    assert brain.update_hold is False, _Says.BRAIN_HOLD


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
    assert installed.lva_kept is True, _Says.INSTALLED_LVA


def control_schema_refusal_is_stuck_safe(m: Any) -> None:
    """(b) A failure the parent's schema cannot follow is STUCK_SAFE; no rollback is attempted."""
    cases = [("p" * index + "s", index) for index in range(_GATES)]
    cases.append(("p" * (_GATES - 1) + "d", _GATES - 1))
    for plan, index in cases:
        stuck = _trail(m, plan)[-1]
        assert stuck.state is m.ReleaseState.STUCK_SAFE, f"{_Says.STUCK_STATE}: {plan}"
        assert stuck.failed_gate is m.GATE_ORDER[index], f"{_Says.STUCK_FAILED}: {plan}"
        assert stuck.next_gate is None, f"{_Says.STUCK_NEXT}: {plan}"
        assert stuck.history == m.GATE_ORDER[:index], f"{_Says.STUCK_HISTORY}: {plan}"
        assert stuck.rollback_history == (), f"{_Says.STUCK_PARENT_PASSED}: {plan}"
        assert stuck.rollback_failed_gate is None, f"{_Says.STUCK_PARENT_FAILED}: {plan}"
        code = _refusal(
            m,
            m.apply_gate,
            stuck,
            m.GATE_ORDER[0],
            passed=True,
            previous_schema_supported=True,
            crashes_in_10m=0,
        )
        assert code is m.ReleaseRefusalCode.ACTIVATION_STATE, f"{_Says.STUCK_CODE}: {plan}"
        # The same failure with the schema supported switches back to the parent's G1.
        supported = plan[:-1] + {"s": "f", "d": "c"}[plan[-1]]
        rolling = _trail(m, supported)[-1]
        assert rolling.state is m.ReleaseState.ROLLING_BACK, f"{_Says.ROLLING_STATE}: {supported}"
        assert rolling.next_gate is m.GATE_ORDER[0], f"{_Says.ROLLING_NEXT}: {supported}"
        assert rolling.failed_gate is m.GATE_ORDER[index], f"{_Says.ROLLING_FAILED}: {supported}"


def control_update_hold_keeps_the_lva(m: Any) -> None:
    """(c) Under UPDATE_HOLD the lva_ read at the start survives every gate and every ending."""
    for plan, final in _PLANS:
        trail = _trail(m, plan)
        for progress in trail:
            assert progress.lva_at_start is True, f"{_Says.WALK_LVA}: {plan}"
            assert progress.lva_kept is True, f"{_Says.WALK_KEPT}: {plan}"
            assert progress.update_hold is True, f"{_Says.WALK_HOLD}: {plan}"
            assert progress.human_stop is False, f"{_Says.WALK_STOP}: {plan}"
        assert trail[-1].state is m.ReleaseState[final], f"{_Says.WALK_END}: {plan}"


def control_update_hold_never_voids_the_lva(m: Any) -> None:
    """(c) A started activation under UPDATE_HOLD cannot lose its lva_ snapshot."""
    for progress in _held_states(m):
        _invariant(_HOLD_NEEDS_LVA, replace, progress, lva_at_start=False)


_VOIDED: Final[dict[str, object]] = {"live_authorized": False, "update_hold": True}
# LVA_VOIDED comes before the brain, order, position, snapshot, disk and selfcheck refusals.
_VOIDED_EXTRAS: Final[tuple[dict[str, object], ...]] = (
    {},
    {"brain_release": True},
    {"brain_release": True, "brain_disarmed": True},
    {"order_in_flight": True},
    {"positions_verified": False},
    {"snapshot_complete": False},
    {"disk_free_gib": 0},
    {"selfcheck_passed": False},
)


def control_hold_without_lva_is_refused(m: Any) -> None:
    """(c) UPDATE_HOLD whose lva_ was voided (STOP LIVE, a key or account change) never starts."""
    for extra in _VOIDED_EXTRAS:
        code = _refusal(m, m.begin_activation, _facts(m, **_VOIDED, **extra))
        assert code is m.ReleaseRefusalCode.LVA_VOIDED, f"{_Says.VOIDED_CODE}: {extra}"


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
    """(d) Exactly 10 GiB starts G1 and each FN31 precondition refuses with its exact code.

    The 10 GiB start comes first: every precondition row keeps the passing 10 GiB, and DISK_LOW
    comes before SELFCHECK_FAILED, so a floor that refused 10 GiB would otherwise show as the
    selfcheck row refused under another code.
    """
    for kind in _KINDS:
        started = m.begin_activation(_facts(m, **kind, disk_free_gib=10))
        assert started.state is m.ReleaseState.ACTIVATING, f"{_Says.FLOOR_STATE}: {kind}"
        assert started.next_gate is m.GATE_ORDER[0], f"{_Says.FLOOR_NEXT}: {kind}"
        for changes, name in _PRECONDITIONS:
            code = _refusal(m, m.begin_activation, _facts(m, **kind, **changes))
            assert code is m.ReleaseRefusalCode[name], (
                f"{_Says.PRECONDITION_CODE}: {kind} {changes}"
            )


_ARMED: Final[dict[str, object]] = {"brain_release": True, "brain_disarmed": False}
# BRAIN_ARMED comes before the order, position, snapshot, disk and selfcheck refusals, LIVE or not.
_ARMED_EXTRAS: Final[tuple[dict[str, object], ...]] = (
    {},
    {"live_authorized": True},
    {"live_authorized": True, "update_hold": True},
    {"order_in_flight": True},
    {"positions_verified": False},
    {"snapshot_complete": False},
    {"disk_free_gib": 0},
    {"selfcheck_passed": False},
)


def control_armed_brain_activation_is_refused(m: Any) -> None:
    """(d) A brain-target release needs disarm instead of UPDATE_HOLD: armed, it never starts."""
    for extra in _ARMED_EXTRAS:
        code = _refusal(m, m.begin_activation, _facts(m, **_ARMED, **extra))
        assert code is m.ReleaseRefusalCode.BRAIN_ARMED, f"{_Says.ARMED_CODE}: {extra}"


def control_armed_brain_progress_is_refused(m: Any) -> None:
    """(d) No started brain-target activation can be armed; INSTALLED may still be armed."""
    for progress in _walk(m, _disarmed_brain(m)):
        _invariant(_BRAIN_NEEDS_DISARM, replace, progress, brain_disarmed=False)
    # The disarm comes with activation, so an INSTALLED brain release is built while armed.
    m.ReleaseProgress(
        state=m.ReleaseState.INSTALLED,
        next_gate=None,
        lva_at_start=True,
        update_hold=False,
        brain_release=True,
        brain_disarmed=False,
    )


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
    assert progress.human_stop is True, _Says.STOPPED_FLAG
    assert progress.lva_at_start is True, _Says.STOPPED_LVA
    assert progress.lva_kept is False, _Says.STOPPED_KEPT
    assert progress.update_hold is True, _Says.STOPPED_HOLD
    assert m.resume_path(progress) is m.ResumePath.HUMAN, _Says.STOPPED_PATH


def control_human_stop_means_human(m: Any) -> None:
    """(e) HX3: after a HUMAN-only stop UPDATE_HOLD never resumes; every ending needs him."""
    for passed in range(_GATES + 1):
        before = _trail(m, "p" * passed)[-1]
        assert before.human_stop is False, f"{_Says.STOP_BEFORE}: {passed}"
        stopped = m.record_human_stop(before)
        assert stopped.state is before.state, f"{_Says.STOP_STATE}: {passed}"
        assert stopped.next_gate is before.next_gate, f"{_Says.STOP_NEXT}: {passed}"
        for ending, final in _stopped_endings(passed):
            trail = [stopped, *_run(m, stopped, ending)]
            for progress in trail:
                _assert_stopped(m, progress)
            assert trail[-1].state is m.ReleaseState[final], f"{_Says.STOP_END}: {passed} {ending}"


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
        assert last.state is m.ReleaseState[final], f"{_Says.OUTCOME_STATE}: {plan}"
        assert last.human_stop is False, f"{_Says.OUTCOME_STOP}: {plan}"
        assert m.resume_path(last) is m.ResumePath[path], f"{_Says.OUTCOME_PATH}: {plan}"
        for progress in flight:
            assert m.resume_path(progress) is m.ResumePath.WAIT, f"{_Says.FLIGHT_PATH}: {plan}"


_CONTROLS: Final[tuple[Callable[[Any], None], ...]] = (
    control_live_running_activation_is_refused,
    control_live_running_progress_is_refused,
    control_schema_refusal_is_stuck_safe,
    control_update_hold_keeps_the_lva,
    control_update_hold_never_voids_the_lva,
    control_hold_without_lva_is_refused,
    control_precondition_refusals,
    control_armed_brain_activation_is_refused,
    control_armed_brain_progress_is_refused,
    control_human_stop_means_human,
    control_resume_path_by_outcome,
)


@pytest.mark.parametrize("control", _CONTROLS, ids=lambda control: control.__name__)
def test_control_on_the_real_module(control: Callable[[Any], None]) -> None:
    control(real)


# --- source identity: the controls' module is the source every mutant is built from ----------


def _imported_file() -> Path:
    """The file the controls' module ``real`` was imported from."""
    return Path(real.__file__)


def _check_source_identity(imported: Path, source: Path) -> None:
    """``imported`` and ``source`` are the same bytes and the same file (lesson 36).

    The file check is valid on every Linux leg: the leg installs its own tree editable
    (scripts/linux_gate.py INSTALL_COMMAND, ``pip install -e`` of the work tree) and runs pytest
    in that same tree, whose tests/conftest.py gives PROJECT_ROOT.
    """
    same_bytes = imported.read_bytes() == source.read_bytes()
    assert same_bytes, _Says.SOURCE_BYTES
    assert imported.resolve() == source.resolve(), _Says.SOURCE_FILE


def test_the_mutants_mutate_the_imported_module() -> None:
    _check_source_identity(_imported_file(), _SOURCE)


def test_source_identity_refuses_another_file(tmp_path: Path) -> None:
    """Mutants of the identity check: one changed byte fails the bytes, equal bytes elsewhere
    fail the file; the imported module itself passes."""
    original = _SOURCE.read_bytes()
    changed = bytes([original[0] ^ 1]) + original[1:]
    assert len(changed) == len(original)
    assert sum(a != b for a, b in zip(changed, original, strict=True)) == 1
    other = tmp_path / "release_model.py"
    other.write_bytes(changed)
    with pytest.raises(AssertionError, match=_said(_Says.SOURCE_BYTES)):
        _check_source_identity(other, _SOURCE)
    other.write_bytes(original)
    with pytest.raises(AssertionError, match=_said(_Says.SOURCE_FILE)):
        _check_source_identity(other, _SOURCE)
    _check_source_identity(_imported_file(), _SOURCE)


# --- mutants: one guard changed, its control must go RED -----------------------------------------

type _Edit = tuple[str, str]


class _Mutant(NamedTuple):
    """One mutant, its control and the kill: the exception type and the match that names it."""

    name: str
    edits: tuple[_Edit, ...]
    control: Callable[[Any], None]
    red: type[BaseException]
    match: str


def _insert(old: str, extra: str) -> _Edit:
    """``old`` with one more keyword argument before its closing comma, parenthesis or line end."""
    for end in (",\n", ")", "\n"):
        if old.endswith(end):
            return old, f"{old.removesuffix(end)}, {extra}{end}"
    raise AssertionError(old)


# Lesson 46: each begin_activation refusal overlaps one ReleaseProgress invariant.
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
_NO_BEGIN_LVA_CHECK: Final = (
    "if facts.update_hold and not facts.live_authorized:\n",
    "if False:\n",
)
_NO_BEGIN_BRAIN_CHECK: Final = (
    "if facts.brain_release and not facts.brain_disarmed:\n",
    "if False:\n",
)
_NO_DISARM_INVARIANT: Final = (f'raise ValueError("{_BRAIN_NEEDS_DISARM}")\n', "pass\n")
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
# Kills by an exception whose whole text is an invariant message or a refusal code.
_LIVE_REFUSED: Final = _exact(_LIVE_NEEDS_HOLD)
_HOLD_REFUSED: Final = _exact(_HOLD_NEEDS_LVA)
_DISARM_REFUSED: Final = _exact(_BRAIN_NEEDS_DISARM)
_REFUSAL_TEXTS: Final = frozenset(_exact(code) for code in real.ReleaseRefusalCode)
# Kills by a helper assertion with its exact detail: begin_activation started instead of refusing,
# a ReleaseProgress was built instead of the invariant, or the invariant refused instead of the
# begin_activation refusal it overlaps.
_STARTED_INSTEAD: Final = _said(_Says.NOT_A_REFUSAL, "None")
_BUILT_INSTEAD: Final = _said(_Says.NOT_THE_INVARIANT, "None")


def _invariant_instead(message: str) -> str:
    return _said(_Says.NOT_A_REFUSAL, repr(ValueError(message)))


_LIVE_RUNNING_MUTANTS: Final = (
    # Bites only because the control asserts the exact type: without the begin_activation check
    # the LIVE invariant still refuses, but with a plain ValueError, not UPDATE_HOLD_REQUIRED.
    _Mutant(
        "activate with LIVE RUNNING: begin_activation check removed",
        (_NO_BEGIN_HOLD_CHECK,),
        control_live_running_activation_is_refused,
        AssertionError,
        _invariant_instead(_LIVE_NEEDS_HOLD),
    ),
    _Mutant(
        "activate with LIVE RUNNING: begin_activation check and LIVE invariant removed",
        (_NO_BEGIN_HOLD_CHECK, _NO_LIVE_INVARIANT),
        control_live_running_activation_is_refused,
        AssertionError,
        _STARTED_INSTEAD,
    ),
    # Equivalent for control_live_running_activation_is_refused (see _EQUIVALENT).
    _Mutant(
        "LIVE invariant removed",
        (_NO_LIVE_INVARIANT,),
        control_live_running_progress_is_refused,
        AssertionError,
        _BUILT_INSTEAD,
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
    # The brain exemption of each overlapping guard: the disarmed brain release of the control
    # meets the refusal itself.
    _Mutant(
        "UPDATE_HOLD required of a disarmed brain release: begin_activation exemption removed",
        (
            (
                _NO_BEGIN_HOLD_CHECK[0],
                "if facts.live_authorized and not facts.update_hold:\n",
            ),
        ),
        control_live_running_activation_is_refused,
        ValueError,
        _exact(real.ReleaseRefusalCode.UPDATE_HOLD_REQUIRED),
    ),
    _Mutant(
        "UPDATE_HOLD required of a disarmed brain release: LIVE invariant exemption removed",
        (("            and not self.brain_release\n", ""),),
        control_live_running_activation_is_refused,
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
        _said(_Says.STUCK_STATE),
    ),
    _Mutant(
        "every failure is STUCK_SAFE, no rollback",
        ((_SCHEMA_CHECK, "if True:\n"),),
        control_schema_refusal_is_stuck_safe,
        AssertionError,
        _said(_Says.ROLLING_STATE),
    ),
    _Mutant(
        "a STUCK_SAFE activation takes the parent's gates",
        (("if progress.state not in _GATED_STATES:\n", "if False:\n"),),
        control_schema_refusal_is_stuck_safe,
        AssertionError,
        _said(_Says.STUCK_CODE),
    ),
)
# The lva_ voided by UPDATE_HOLD, at the start and at every transition. Each single mutant goes RED
# through the overlapping invariant (a ValueError); with that invariant removed too, the control's
# own first assertion goes RED (lesson 46).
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
        _said(_Says.WALK_LVA),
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
        _said(_Says.WALK_KEPT),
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
            _said(_Says.WALK_LVA),
        )
        for where, old in _TRANSITIONS
    ),
    # Equivalent for control_update_hold_keeps_the_lva and control_hold_without_lva_is_refused
    # (see _EQUIVALENT).
    _Mutant(
        "update_hold-without-lva invariant removed",
        (_NO_HOLD_INVARIANT,),
        control_update_hold_never_voids_the_lva,
        AssertionError,
        _BUILT_INSTEAD,
    ),
    # Bites only because the control asserts the exact type: without the LVA_VOIDED check the
    # update_hold-without-lva invariant still refuses, with a plain ValueError.
    _Mutant(
        "lva_ voided before activation: begin_activation LVA_VOIDED check removed",
        (_NO_BEGIN_LVA_CHECK,),
        control_hold_without_lva_is_refused,
        AssertionError,
        _invariant_instead(_HOLD_NEEDS_LVA),
    ),
    # The whole refusal: the check and the invariant it overlaps.
    _Mutant(
        "lva_ voided before activation: LVA_VOIDED check and update_hold-without-lva invariant"
        " removed",
        (_NO_BEGIN_LVA_CHECK, _NO_HOLD_INVARIANT),
        control_hold_without_lva_is_refused,
        AssertionError,
        _STARTED_INSTEAD,
    ),
)
_PRECONDITION_MUTANTS: Final = (
    _Mutant(
        "order in flight tolerated",
        (("if facts.order_in_flight:\n", "if False:\n"),),
        control_precondition_refusals,
        AssertionError,
        _STARTED_INSTEAD,
    ),
    _Mutant(
        "unprotected position tolerated",
        (("if not facts.positions_verified:\n", "if False:\n"),),
        control_precondition_refusals,
        AssertionError,
        _STARTED_INSTEAD,
    ),
    _Mutant(
        "no fresh snapshot tolerated",
        (("if not facts.snapshot_complete:\n", "if False:\n"),),
        control_precondition_refusals,
        AssertionError,
        _STARTED_INSTEAD,
    ),
    _Mutant(
        "exactly 10 GiB refused",
        ((_DISK_CHECK, "if facts.disk_free_gib <= DISK_FREE_MIN_GIB:\n"),),
        control_precondition_refusals,
        ValueError,
        _exact(real.ReleaseRefusalCode.DISK_LOW),
    ),
    _Mutant(
        "9 GiB tolerated",
        ((_DISK_CHECK, "if facts.disk_free_gib < DISK_FREE_MIN_GIB - 1:\n"),),
        control_precondition_refusals,
        AssertionError,
        _STARTED_INSTEAD,
    ),
    _Mutant(
        "disk floor lowered to 9 GiB",
        (("DISK_FREE_MIN_GIB: Final = 10\n", "DISK_FREE_MIN_GIB: Final = 9\n"),),
        control_precondition_refusals,
        AssertionError,
        _STARTED_INSTEAD,
    ),
    _Mutant(
        "failed selfcheck tolerated",
        (("if not facts.selfcheck_passed:\n", "if False:\n"),),
        control_precondition_refusals,
        AssertionError,
        _STARTED_INSTEAD,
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
        _said(_Says.PRECONDITION_CODE),
    ),
    # Bites only because the control asserts the exact type: without the BRAIN_ARMED check the
    # brain disarm invariant still refuses, with a plain ValueError.
    _Mutant(
        "an armed brain release activates: begin_activation BRAIN_ARMED check removed",
        (_NO_BEGIN_BRAIN_CHECK,),
        control_armed_brain_activation_is_refused,
        AssertionError,
        _invariant_instead(_BRAIN_NEEDS_DISARM),
    ),
    # The whole refusal: the check and the invariant it overlaps.
    _Mutant(
        "an armed brain release activates: BRAIN_ARMED check and brain disarm invariant removed",
        (_NO_BEGIN_BRAIN_CHECK, _NO_DISARM_INVARIANT),
        control_armed_brain_activation_is_refused,
        AssertionError,
        _STARTED_INSTEAD,
    ),
    # Equivalent for control_armed_brain_activation_is_refused (see _EQUIVALENT).
    _Mutant(
        "brain disarm invariant removed",
        (_NO_DISARM_INVARIANT,),
        control_armed_brain_progress_is_refused,
        AssertionError,
        _BUILT_INSTEAD,
    ),
    _Mutant(
        "brain disarm required even while INSTALLED",
        (
            (
                "self.state is not ReleaseState.INSTALLED\n            and self.brain_release\n",
                "self.brain_release\n",
            ),
        ),
        control_armed_brain_progress_is_refused,
        ValueError,
        _DISARM_REFUSED,
    ),
)
_RESUME_MUTANTS: Final = (
    _Mutant(
        "a HUMAN-only stop ignored",
        ((_RESUME_HUMAN, "if progress.state is ReleaseState.STUCK_SAFE:\n"),),
        control_human_stop_means_human,
        AssertionError,
        _said(_Says.STOPPED_PATH),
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
        _said(_Says.STOPPED_PATH),
    ),
    _Mutant(
        "a HUMAN-only stop not recorded",
        ((_RECORD_STOP, "return progress\n"),),
        control_human_stop_means_human,
        AssertionError,
        _said(_Says.STOPPED_FLAG),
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
        _said(_Says.STOPPED_HOLD),
    ),
    *(
        _Mutant(
            f"HUMAN-only stop cleared at {where}",
            (_insert(old, "human_stop=False"),),
            control_human_stop_means_human,
            AssertionError,
            _said(_Says.STOPPED_FLAG),
        )
        for where, old in _TRANSITIONS
    ),
    _Mutant(
        "STUCK_SAFE resumes without him (C9)",
        ((_RESUME_HUMAN, "if progress.human_stop:\n"),),
        control_resume_path_by_outcome,
        AssertionError,
        _said(_Says.OUTCOME_PATH),
    ),
    _Mutant(
        "ROLLED_BACK never reaches the predicate",
        ((_RESUME_PREDICATE, "if progress.state is ReleaseState.ACTIVE:\n"),),
        control_resume_path_by_outcome,
        AssertionError,
        _said(_Says.OUTCOME_PATH),
    ),
    _Mutant(
        "ACTIVE never reaches the predicate",
        ((_RESUME_PREDICATE, "if progress.state is ReleaseState.ROLLED_BACK:\n"),),
        control_resume_path_by_outcome,
        AssertionError,
        _said(_Says.OUTCOME_PATH),
    ),
    _Mutant(
        "an unfinished activation resumes",
        (("return ResumePath.WAIT\n", "return ResumePath.PREDICATE\n"),),
        control_resume_path_by_outcome,
        AssertionError,
        _said(_Says.FLIGHT_PATH),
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


# Lesson 46: single mutants of an overlapping guard that one control cannot see, each killed by the
# control of the guard itself (its _MUTANTS row, with the same name, edits and kill); the whole
# refusal is a _MUTANTS row of the control that sees it. Reason (from the source;
# test_equivalent_single_mutant_is_killed_by_another_control measures it on Linux):
# - LIVE invariant removed: begin_activation refuses UPDATE_HOLD_REQUIRED before it builds a
#   ReleaseProgress, so the activation control never reaches the removed raise.
# - update_hold-without-lva invariant removed: begin_activation copies lva_at_start from
#   live_authorized and no transition writes it, so the walk never builds a held progress without
#   the lva_; and begin_activation refuses LVA_VOIDED before it builds a ReleaseProgress.
# - brain disarm invariant removed: begin_activation refuses BRAIN_ARMED before it builds a
#   ReleaseProgress.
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
    _Equivalent(
        "update_hold-without-lva invariant removed",
        (_NO_HOLD_INVARIANT,),
        control_hold_without_lva_is_refused,
        control_update_hold_never_voids_the_lva,
    ),
    _Equivalent(
        "brain disarm invariant removed",
        (_NO_DISARM_INVARIANT,),
        control_armed_brain_activation_is_refused,
        control_armed_brain_progress_is_refused,
    ),
)


def _mutated_source(edits: tuple[_Edit, ...]) -> str:
    _check_source_identity(_imported_file(), _SOURCE)
    original = _SOURCE.read_text(encoding="utf-8")
    source = original
    for old, new in edits:
        assert original.count(old) == 1, f"{_Says.ANCHOR_IN_SOURCE}: {old!r}"
        assert source.count(old) == 1, f"{_Says.ANCHOR_AFTER_EDITS}: {old!r}"
        source = source.replace(old, new)
    return source


def _mutant(edits: tuple[_Edit, ...]) -> ModuleType:
    module = ModuleType("release_model_mutant")
    code = compile(_mutated_source(edits), str(_SOURCE), "exec")
    exec(code, module.__dict__)  # noqa: S102 - the in-memory mutant
    return module


def _kills(row: _Mutant, module: ModuleType, control: Callable[[Any], None]) -> None:
    """``control`` on ``module`` fails exactly as ``row`` says: type, match and exact class."""
    with pytest.raises(row.red, match=row.match) as raised:
        control(module)
    exact = module.ReleaseRefusalError if row.match in _REFUSAL_TEXTS else row.red
    assert type(raised.value) is exact, f"{_Says.KILL_TYPE}: {row.name} {raised.value!r}"


@pytest.mark.parametrize("mutant", _MUTANTS, ids=[mutant.name for mutant in _MUTANTS])
def test_mutant_turns_its_control_red(mutant: _Mutant) -> None:
    mutant.control(real)
    _kills(mutant, _mutant(mutant.edits), mutant.control)


def test_unmutated_copy_passes_every_control() -> None:
    """The mutant loader itself changes nothing: an identical copy is GREEN on every control."""
    copy = _mutant((("def resume_path(", "def resume_path("),))
    assert copy is not real
    for control in _CONTROLS:
        control(copy)


@pytest.mark.parametrize(
    "equivalent",
    _EQUIVALENT,
    ids=[f"{equivalent.name} vs {equivalent.survives.__name__}" for equivalent in _EQUIVALENT],
)
def test_equivalent_single_mutant_is_killed_by_another_control(equivalent: _Equivalent) -> None:
    rows = [
        mutant
        for mutant in _MUTANTS
        if (mutant.name, mutant.edits, mutant.control)
        == (equivalent.name, equivalent.edits, equivalent.killed_by)
    ]
    assert len(rows) == 1, equivalent.name
    assert equivalent.survives in _CONTROLS
    assert equivalent.survives is not equivalent.killed_by
    module = _mutant(equivalent.edits)
    equivalent.survives(module)
    _kills(rows[0], module, equivalent.killed_by)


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


def test_every_mutant_names_its_kill() -> None:
    """An AssertionError row matches one _Says message; a ValueError row one exact text."""
    leads = tuple(f"^{re.escape(says)}" for says in _Says)
    texts = {*_REFUSAL_TEXTS, _LIVE_REFUSED, _HOLD_REFUSED, _DISARM_REFUSED}
    for mutant in _MUTANTS:
        re.compile(mutant.match)
        if mutant.red is AssertionError:
            assert mutant.match.startswith(leads), mutant.name
        else:
            assert mutant.red is ValueError, mutant.name
            assert mutant.match in texts, mutant.name


def test_assertion_messages_are_distinct_and_plain() -> None:
    values = [says.value for says in _Says]
    for value in values:
        assert [other for other in values if other.startswith(value)] == [value], value
        assert "\n" not in value, value
        assert "%" not in value, value


def _said_member(message: ast.expr | None) -> str | None:
    """The _Says member an assert message names: the whole message, or the lead of an f-string
    whose detail follows after ": "; None for any other message or none."""
    lead = message
    if isinstance(lead, ast.JoinedStr):
        values: list[ast.expr | None] = [*lead.values, None, None]
        first, second = values[0], values[1]
        separated = isinstance(second, ast.Constant) and str(second.value).startswith(": ")
        lead = first.value if separated and isinstance(first, ast.FormattedValue) else None
    if (
        isinstance(lead, ast.Attribute)
        and isinstance(lead.value, ast.Name)
        and lead.value.id == "_Says"
    ):
        return lead.attr
    return None


def _assert_members(source: str) -> Counter[str | None]:
    """How often each _Says member names an assert outside the test functions of ``source``."""
    return Counter(
        _said_member(node.msg)
        for function in ast.parse(source).body
        if isinstance(function, ast.FunctionDef) and not function.name.startswith("test_")
        for node in ast.walk(function)
        if isinstance(node, ast.Assert)
    )


def test_every_assertion_says_its_own_message() -> None:
    members = _assert_members(Path(__file__).read_text(encoding="utf-8"))
    assert members == Counter(says.name for says in _Says)


def test_message_rule_sees_a_shared_or_missing_message() -> None:
    """Mutants of the rule: a shared member, a message without one and a detail without ": "."""
    sample = (
        "def control_x(m):\n"
        "    assert m, _Says.HELD_LVA\n"
        "    assert m, f'{_Says.HELD_LVA}: {m}'\n"
        "    assert m\n"
        "    assert m, f'{_Says.HELD_HOLD} {m}'\n"
        "def test_x(m):\n"
        "    assert m, _Says.HELD_STATE\n"
    )
    assert _assert_members(sample) == Counter({"HELD_LVA": 2, None: 2})
