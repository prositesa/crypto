"""FN31 gate judge G1-G8: verdicts, deadlines, the crash window and the feed into release_model.

Every control takes the module under test, so the same control runs on the real module and on an
in-memory mutant of its source (one guard removed); the mutant must turn its control RED.
"""

import ast
from collections.abc import Callable
from types import ModuleType
from typing import Any, Final

import pytest

import trader_domain.release_gates as real
from tests.conftest import PROJECT_ROOT
from trader.recon.recovery import StartState
from trader_domain.contract_family import ContractFamily
from trader_domain.release_model import (
    GATE_ORDER,
    ReleaseFacts,
    ReleaseGate,
    ReleaseProgress,
    ReleaseRefusalCode,
    ReleaseRefusalError,
    ReleaseState,
    ResumePath,
    begin_activation,
    resume_path,
)
from trader_domain.venues import VenueId

_SOURCE: Final = PROJECT_ROOT / "src" / "trader_domain" / "release_gates.py"
S: Final = 1_000_000_000
START: Final = 5_000 * S
# The FN31 gates table, typed here as literals so a changed deadline in the product is caught.
_DEADLINE_S: Final = {
    ReleaseGate.G1: 30,
    ReleaseGate.G2: 60,
    ReleaseGate.G3: 60,
    ReleaseGate.G4: 60,
    ReleaseGate.G5: 120,
    ReleaseGate.G6: 120,
    ReleaseGate.G7: 30,
    ReleaseGate.G8: 600,
}
_TIMED_GATES: Final = GATE_ORDER[:-1]
_FOUR_GROUPS: Final = frozenset({"USDT/USDC perpetual", "quarterly", "TradFi", "COIN-M"})
_FACTS: Final[dict[str, Any]] = {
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


def _deadline(gate: ReleaseGate) -> int:
    return START + _DEADLINE_S[gate] * S


def _row(m: Any, venue: VenueId = VenueId.BINANCE, **changes: Any) -> Any:
    values: dict[str, Any] = {
        "venue": venue,
        "time_read": True,
        "offset_ms": 999,
        "key_exists": True,
        "account_read": True,
    }
    return m.VenueClockRow(**{**values, **changes})


def _g2(m: Any, written: int | None, state: str | None) -> Any:
    return m.G2Observation(
        alive_written_mono_ns=written,
        start_state=None if state is None else m.CoreStartState(state),
    )


def _g5(m: Any, **changes: bool) -> Any:
    values = {
        "sequence_complete": True,
        "protection_verified": True,
        "exchange_fault": False,
        "durability_violation": False,
    }
    return m.G5Observation(**{**values, **changes})


def _passing(m: Any, gate: ReleaseGate, start: int = START) -> Any:
    """The healthy observation of ``gate`` for a gate started at ``start``."""
    builders: dict[ReleaseGate, Callable[[], Any]] = {
        ReleaseGate.G1: lambda: m.G1Observation(services_started=True, selfcheck_exit=0),
        ReleaseGate.G2: lambda: _g2(m, start + 1, "RUNNING"),
        ReleaseGate.G3: lambda: m.G3Observation(writer_open=True, schema_version=7, schema_to=7),
        ReleaseGate.G4: lambda: m.G4Observation(venues=(_row(m),)),
        ReleaseGate.G5: lambda: _g5(m),
        ReleaseGate.G6: lambda: m.G6Observation(hub_ready=True, ready_groups=_FOUR_GROUPS),
        ReleaseGate.G7: lambda: m.G7Observation(healthz_status=200),
        ReleaseGate.G8: lambda: m.G8Observation(crash_mono_ns=()),
    }
    return builders[gate]()


def _waiting(m: Any, gate: ReleaseGate) -> Any:
    """An observation of ``gate`` in which nothing has happened yet."""
    builders: dict[ReleaseGate, Callable[[], Any]] = {
        ReleaseGate.G1: lambda: m.G1Observation(services_started=False, selfcheck_exit=None),
        ReleaseGate.G2: lambda: _g2(m, None, None),
        ReleaseGate.G3: lambda: m.G3Observation(
            writer_open=False, schema_version=None, schema_to=7
        ),
        ReleaseGate.G4: lambda: m.G4Observation(
            venues=(_row(m, time_read=False, offset_ms=None, account_read=False),)
        ),
        ReleaseGate.G5: lambda: _g5(m, sequence_complete=False, protection_verified=False),
        ReleaseGate.G6: lambda: m.G6Observation(hub_ready=False, ready_groups=frozenset()),
        ReleaseGate.G7: lambda: m.G7Observation(healthz_status=None),
        ReleaseGate.G8: lambda: m.G8Observation(crash_mono_ns=()),
    }
    return builders[gate]()


def _judge(m: Any, gate: ReleaseGate, observation: Any, now: int, start: int = START) -> Any:
    return m.judge(gate, observation, started_mono_ns=start, now_mono_ns=now)


def _is(m: Any, judgement: Any, verdict: str, failure: str | None = None) -> None:
    assert judgement.verdict is m.GateVerdict(verdict)
    assert judgement.failure is (None if failure is None else m.GateFailure(failure))


# --- controls: each runs its subject on a concrete input ------------------------------------------


def control_deadline(m: Any) -> None:
    for gate in _TIMED_GATES:
        waiting = _waiting(m, gate)
        _is(m, _judge(m, gate, waiting, START), "PENDING")
        _is(m, _judge(m, gate, waiting, _deadline(gate) - 1), "PENDING")
        _is(m, _judge(m, gate, waiting, _deadline(gate)), "FAIL", "DEADLINE")
        _is(m, _judge(m, gate, waiting, _deadline(gate) + 99 * S), "FAIL", "DEADLINE")


def control_pass(m: Any) -> None:
    for gate in _TIMED_GATES:
        healthy = _passing(m, gate)
        _is(m, _judge(m, gate, healthy, START + 1), "PASS")
        _is(m, _judge(m, gate, healthy, _deadline(gate) - 1), "PASS")
        _is(m, _judge(m, gate, healthy, _deadline(gate)), "PASS")


def control_g1_selfcheck(m: Any) -> None:
    for code in (1, -9, 78):
        for started in (False, True):
            observation = m.G1Observation(services_started=started, selfcheck_exit=code)
            _is(m, _judge(m, ReleaseGate.G1, observation, START), "FAIL", "SELFCHECK_FAILED")
            late = _judge(m, ReleaseGate.G1, observation, _deadline(ReleaseGate.G1) + S)
            _is(m, late, "FAIL", "SELFCHECK_FAILED")
    half = m.G1Observation(services_started=False, selfcheck_exit=0)
    _is(m, _judge(m, ReleaseGate.G1, half, START + S), "PENDING")
    other = m.G1Observation(services_started=True, selfcheck_exit=None)
    _is(m, _judge(m, ReleaseGate.G1, other, START + S), "PENDING")


def control_g2_halted(m: Any) -> None:
    halted = _g2(m, START + 1, "HALTED")
    _is(m, _judge(m, ReleaseGate.G2, halted, START + 2), "FAIL", "CORE_HALTED")
    _is(m, _judge(m, ReleaseGate.G2, halted, START + 60 * S), "FAIL", "CORE_HALTED")


def control_g2_states(m: Any) -> None:
    _is(m, _judge(m, ReleaseGate.G2, _g2(m, START + 1, "DEGRADED"), START + 2), "PASS")
    _is(m, _judge(m, ReleaseGate.G2, _g2(m, START + 1, "WAITING"), START + 2), "PENDING")
    late = _judge(m, ReleaseGate.G2, _g2(m, START + 1, "WAITING"), START + 60 * S)
    _is(m, late, "FAIL", "DEADLINE")


def control_g2_written_after_start(m: Any) -> None:
    """A core.alive written at or before the gate's start is the old process's word."""
    for written in (START, START - 1, 0):
        for state in ("RUNNING", "DEGRADED", "HALTED"):
            stale = _g2(m, written, state)
            _is(m, _judge(m, ReleaseGate.G2, stale, START + S), "PENDING")
            _is(m, _judge(m, ReleaseGate.G2, stale, START + 60 * S), "FAIL", "DEADLINE")


def control_g2_age(m: Any) -> None:
    written = START + 1
    fresh = _g2(m, written, "RUNNING")
    _is(m, _judge(m, ReleaseGate.G2, fresh, written + 60 * S), "PASS")
    _is(m, _judge(m, ReleaseGate.G2, fresh, written + 60 * S + 1), "FAIL", "DEADLINE")
    old_halt = _g2(m, written, "HALTED")
    _is(m, _judge(m, ReleaseGate.G2, old_halt, written + 60 * S + 1), "FAIL", "DEADLINE")


def control_g3_ahead(m: Any) -> None:
    for writer in (False, True):
        ahead = m.G3Observation(writer_open=writer, schema_version=8, schema_to=7)
        _is(m, _judge(m, ReleaseGate.G3, ahead, START), "FAIL", "SCHEMA_AHEAD")
    behind = m.G3Observation(writer_open=True, schema_version=6, schema_to=7)
    _is(m, _judge(m, ReleaseGate.G3, behind, START + S), "PENDING")
    closed = m.G3Observation(writer_open=False, schema_version=7, schema_to=7)
    _is(m, _judge(m, ReleaseGate.G3, closed, START + S), "PENDING")


def control_g4_offset(m: Any) -> None:
    for offset in (0, 999, -999):
        ok = m.G4Observation(venues=(_row(m, offset_ms=offset),))
        _is(m, _judge(m, ReleaseGate.G4, ok, START + S), "PASS")
    for offset in (1000, -1000, 5000):
        off = m.G4Observation(venues=(_row(m, offset_ms=offset),))
        _is(m, _judge(m, ReleaseGate.G4, off, START + S), "PENDING")
        _is(m, _judge(m, ReleaseGate.G4, off, _deadline(ReleaseGate.G4)), "FAIL", "DEADLINE")


def control_g4_account(m: Any) -> None:
    unread = m.G4Observation(venues=(_row(m, account_read=False),))
    _is(m, _judge(m, ReleaseGate.G4, unread, START + S), "PENDING")
    keyless = m.G4Observation(venues=(_row(m, key_exists=False, account_read=False),))
    _is(m, _judge(m, ReleaseGate.G4, keyless, START + S), "PASS")


def control_g4_every_venue(m: Any) -> None:
    both = m.G4Observation(venues=(_row(m), _row(m, VenueId.BYBIT, offset_ms=-3)))
    _is(m, _judge(m, ReleaseGate.G4, both, START + S), "PASS")
    one_bad = m.G4Observation(venues=(_row(m), _row(m, VenueId.OKX, offset_ms=1000)))
    _is(m, _judge(m, ReleaseGate.G4, one_bad, START + S), "PENDING")


def control_g5_exchange_fault(m: Any) -> None:
    for extra in ({}, {"durability_violation": True}):
        fault = _g5(m, exchange_fault=True, **extra)
        _is(m, _judge(m, ReleaseGate.G5, fault, START), "FAIL", "EXCHANGE_FAULT")
        late = _judge(m, ReleaseGate.G5, fault, _deadline(ReleaseGate.G5) + S)
        _is(m, late, "FAIL", "EXCHANGE_FAULT")


def control_g5_durability(m: Any) -> None:
    violation = _g5(m, durability_violation=True)
    _is(m, _judge(m, ReleaseGate.G5, violation, START), "FAIL", "DURABILITY_VIOLATION")


def control_g5_needs_both(m: Any) -> None:
    for name in ("sequence_complete", "protection_verified"):
        _is(m, _judge(m, ReleaseGate.G5, _g5(m, **{name: False}), START + S), "PENDING")


def control_g6_groups(m: Any) -> None:
    for group in _FOUR_GROUPS:
        partial = m.G6Observation(hub_ready=True, ready_groups=_FOUR_GROUPS - {group})
        _is(m, _judge(m, ReleaseGate.G6, partial, START + S), "PENDING")
    not_ready = m.G6Observation(hub_ready=False, ready_groups=_FOUR_GROUPS)
    _is(m, _judge(m, ReleaseGate.G6, not_ready, START + S), "PENDING")


def control_g7_only_200(m: Any) -> None:
    for status in (503, 204, 500, 100, 599):
        answer = m.G7Observation(healthz_status=status)
        _is(m, _judge(m, ReleaseGate.G7, answer, START + S), "PENDING")
        _is(m, _judge(m, ReleaseGate.G7, answer, _deadline(ReleaseGate.G7)), "FAIL", "DEADLINE")


def control_g8_window(m: Any) -> None:
    gate = ReleaseGate.G8
    quiet = m.G8Observation(crash_mono_ns=())
    _is(m, _judge(m, gate, quiet, START), "PENDING")
    _is(m, _judge(m, gate, quiet, _deadline(gate) - 1), "PENDING")
    passed = _judge(m, gate, quiet, _deadline(gate))
    _is(m, passed, "PASS")
    assert passed.crashes_in_10m == 0
    two = m.G8Observation(crash_mono_ns=(START + S, START + 2 * S))
    _is(m, _judge(m, gate, two, _deadline(gate) - 1), "PENDING")
    survived = _judge(m, gate, two, _deadline(gate))
    _is(m, survived, "PASS")
    assert survived.crashes_in_10m == 2


def control_g8_crash_limit(m: Any) -> None:
    gate = ReleaseGate.G8
    three = m.G8Observation(crash_mono_ns=(START + S, START + 2 * S, START + 3 * S))
    early = _judge(m, gate, three, START + 3 * S)
    _is(m, early, "FAIL", "CRASH_LIMIT")
    assert early.crashes_in_10m == 3
    _is(m, _judge(m, gate, three, _deadline(gate)), "FAIL", "CRASH_LIMIT")
    edges = m.G8Observation(crash_mono_ns=(START, START + 300 * S, START + 600 * S))
    _is(m, _judge(m, gate, edges, _deadline(gate)), "FAIL", "CRASH_LIMIT")


def control_crashes_in_window(m: Any) -> None:
    assert m.crashes_in_window(()) == 0
    assert m.crashes_in_window((7,)) == 1
    assert m.crashes_in_window((0, 300 * S, 600 * S)) == 3
    assert m.crashes_in_window((0, 300 * S, 600 * S + 1)) == 2
    assert m.crashes_in_window((0, 1, 601 * S, 602 * S, 603 * S, 1300 * S)) == 3
    assert m.crashes_in_window((5, 5, 5)) == 3
    assert m.crashes_in_window((0, 10, 20), window_ns=10) == 2


def control_judge_refuses_other_gate_type(m: Any) -> None:
    for index, gate in enumerate(GATE_ORDER):
        other = GATE_ORDER[(index + 1) % len(GATE_ORDER)]
        with pytest.raises(TypeError, match=r"^gate G\d takes a G\dObservation$"):
            _judge(m, gate, _passing(m, other), START + 1)


def control_judge_refuses_time_reversal(m: Any) -> None:
    for gate in GATE_ORDER:
        with pytest.raises(ValueError, match=r"^now_mono_ns cannot be before started_mono_ns$"):
            _judge(m, gate, _waiting(m, gate), START - 1)


def control_g2_refuses_future_alive(m: Any) -> None:
    with pytest.raises(ValueError, match=r"^core\.alive cannot be written after now$"):
        _judge(m, ReleaseGate.G2, _g2(m, START + 10, "RUNNING"), START + 9)


def control_g8_refuses_foreign_crash(m: Any) -> None:
    for crashes, now in (((START - 1,), START + S), ((START + 2 * S,), START + S)):
        with pytest.raises(ValueError, match=r"^crash times must lie between"):
            _judge(m, ReleaseGate.G8, m.G8Observation(crash_mono_ns=crashes), now)


def _activation() -> ReleaseProgress:
    return begin_activation(ReleaseFacts(**_FACTS))


def _pass_gates(m: Any, progress: ReleaseProgress, start: int) -> tuple[ReleaseProgress, int]:
    """Drive every remaining gate to PASS; each gate starts when the one before it ended."""
    while progress.next_gate is not None:
        gate = progress.next_gate
        early = _judge(m, gate, _waiting(m, gate), start, start)
        assert m.step(progress, gate, early, previous_schema_supported=True) is progress
        now = start + _DEADLINE_S[gate] * S if gate is ReleaseGate.G8 else start + 2
        done = _judge(m, gate, _passing(m, gate, start), now, start)
        _is(m, done, "PASS")
        progress = m.step(progress, gate, done, previous_schema_supported=True)
        start = now
    return progress, start


def _forced_failure(m: Any, gate: ReleaseGate, start: int) -> tuple[Any, int]:
    """The gate's own unhealthy fact where it has one, else its deadline."""
    facts: dict[ReleaseGate, Callable[[], Any]] = {
        ReleaseGate.G1: lambda: m.G1Observation(services_started=True, selfcheck_exit=1),
        ReleaseGate.G2: lambda: _g2(m, start + 1, "HALTED"),
        ReleaseGate.G3: lambda: m.G3Observation(writer_open=True, schema_version=8, schema_to=7),
        ReleaseGate.G5: lambda: _g5(m, exchange_fault=True),
        ReleaseGate.G8: lambda: m.G8Observation(crash_mono_ns=(start + 1, start + 2, start + 3)),
    }
    if gate in facts:
        return facts[gate](), start + 3
    return _waiting(m, gate), start + _DEADLINE_S[gate] * S


def _run_until(m: Any, failing: ReleaseGate, *, schema_ok: bool) -> tuple[ReleaseProgress, int]:
    progress = _activation()
    start = START
    while progress.next_gate is not failing:
        gate = progress.next_gate
        assert gate is not None
        done = _judge(m, gate, _passing(m, gate, start), start + 2, start)
        progress = m.step(progress, gate, done, previous_schema_supported=schema_ok)
        start += 2
    observation, now = _forced_failure(m, failing, start)
    failed = _judge(m, failing, observation, now, start)
    assert failed.verdict is m.GateVerdict.FAIL
    return m.step(progress, failing, failed, previous_schema_supported=schema_ok), now


def control_forced_failure_rolls_back(m: Any) -> None:
    for failing in GATE_ORDER:
        progress, now = _run_until(m, failing, schema_ok=True)
        assert progress.state is ReleaseState.ROLLING_BACK
        assert progress.failed_gate is failing
        assert progress.history == GATE_ORDER[: GATE_ORDER.index(failing)]
        assert progress.next_gate is ReleaseGate.G1
        parent, _ = _pass_gates(m, progress, now)
        assert parent.state is ReleaseState.ROLLED_BACK
        assert parent.rollback_history == GATE_ORDER
        assert resume_path(parent) is ResumePath.PREDICATE


def control_all_pass_is_active(m: Any) -> None:
    progress, _ = _pass_gates(m, _activation(), START)
    assert progress.state is ReleaseState.ACTIVE
    assert progress.history == GATE_ORDER
    assert resume_path(progress) is ResumePath.PREDICATE


def control_schema_refusal_is_stuck_safe(m: Any) -> None:
    for failing in GATE_ORDER:
        progress, _ = _run_until(m, failing, schema_ok=False)
        assert progress.state is ReleaseState.STUCK_SAFE
        assert progress.failed_gate is failing
        assert progress.rollback_history == ()
        assert resume_path(progress) is ResumePath.HUMAN


def control_parent_failure_is_stuck_safe(m: Any) -> None:
    progress, now = _run_until(m, ReleaseGate.G3, schema_ok=True)
    gate = ReleaseGate.G1
    late = _judge(m, gate, _waiting(m, gate), now + 30 * S, now)
    _is(m, late, "FAIL", "DEADLINE")
    stuck = m.step(progress, gate, late, previous_schema_supported=True)
    assert stuck.state is ReleaseState.STUCK_SAFE
    assert stuck.rollback_failed_gate is ReleaseGate.G1


def control_step_pending_changes_nothing(m: Any) -> None:
    progress = _activation()
    for schema_ok in (True, False):
        pending = _judge(m, ReleaseGate.G1, _waiting(m, ReleaseGate.G1), START + S)
        _is(m, pending, "PENDING")
        assert m.step(progress, ReleaseGate.G1, pending, previous_schema_supported=schema_ok) is (
            progress
        )


def control_step_refuses_wrong_gate(m: Any) -> None:
    progress = _activation()
    g2 = _judge(m, ReleaseGate.G2, _waiting(m, ReleaseGate.G2), START)
    g1 = _judge(m, ReleaseGate.G1, _waiting(m, ReleaseGate.G1), START)
    for gate, judgement in ((ReleaseGate.G2, g2), (ReleaseGate.G1, g2), (ReleaseGate.G2, g1)):
        with pytest.raises(ReleaseRefusalError) as refused:
            m.step(progress, gate, judgement, previous_schema_supported=True)
        assert refused.value.code is ReleaseRefusalCode.GATE_ORDER
    active, _ = _pass_gates(m, progress, START)
    with pytest.raises(ReleaseRefusalError) as ended:
        m.step(active, ReleaseGate.G1, g1, previous_schema_supported=True)
    assert ended.value.code is ReleaseRefusalCode.ACTIVATION_STATE


_CONTROLS: Final[tuple[Callable[[Any], None], ...]] = (
    control_deadline,
    control_pass,
    control_g1_selfcheck,
    control_g2_halted,
    control_g2_states,
    control_g2_written_after_start,
    control_g2_age,
    control_g3_ahead,
    control_g4_offset,
    control_g4_account,
    control_g4_every_venue,
    control_g5_exchange_fault,
    control_g5_durability,
    control_g5_needs_both,
    control_g6_groups,
    control_g7_only_200,
    control_g8_window,
    control_g8_crash_limit,
    control_crashes_in_window,
    control_judge_refuses_other_gate_type,
    control_judge_refuses_time_reversal,
    control_g2_refuses_future_alive,
    control_g8_refuses_foreign_crash,
    control_forced_failure_rolls_back,
    control_all_pass_is_active,
    control_schema_refusal_is_stuck_safe,
    control_parent_failure_is_stuck_safe,
    control_step_pending_changes_nothing,
    control_step_refuses_wrong_gate,
)


@pytest.mark.parametrize("control", _CONTROLS, ids=lambda control: control.__name__)
def test_control_on_the_real_module(control: Callable[[Any], None]) -> None:
    control(real)


# --- mutants: one guard removed, its control must go RED -----------------------------------------

_NOT_RAISED: Final = pytest.fail.Exception

# (name, exact source text, replacement, control, how the control goes RED)
_MUTANTS: Final[tuple[tuple[str, str, str, Callable[[Any], None], type[BaseException]], ...]] = (
    (
        "skip G5",
        "        if self.exchange_fault:\n",
        "        return _PASSED\n        if self.exchange_fault:\n",
        control_forced_failure_rolls_back,
        AssertionError,
    ),
    (
        "skip G5 (fact)",
        "        if self.exchange_fault:\n",
        "        if False:\n",
        control_g5_exchange_fault,
        AssertionError,
    ),
    (
        "deadline removed",
        "    if raw.verdict is GateVerdict.PENDING and elapsed_ns >= gate.deadline_s * NS_PER_S:\n",
        "    if False:\n",
        control_deadline,
        AssertionError,
    ),
    (
        "crash limit > instead of >=",
        "        if count >= CRASH_ROLLBACK_LIMIT:\n",
        "        if count > CRASH_ROLLBACK_LIMIT:\n",
        control_g8_crash_limit,
        ValueError,
    ),
    (
        "crash window excludes its far end",
        "        while crash - crash_mono_ns[oldest] > window_ns:\n",
        "        while crash - crash_mono_ns[oldest] >= window_ns:\n",
        control_crashes_in_window,
        AssertionError,
    ),
    (
        "G1 non-zero selfcheck tolerated",
        "        if self.selfcheck_exit is not None and self.selfcheck_exit != 0:\n",
        "        if False:\n",
        control_g1_selfcheck,
        AssertionError,
    ),
    (
        "G2 HALTED tolerated",
        "        if self.start_state is CoreStartState.HALTED:\n",
        "        if False:\n",
        control_g2_halted,
        AssertionError,
    ),
    (
        "G2 WAITING passes",
        "        if self.start_state in _HEALTHY_START:\n",
        "        if True:\n",
        control_g2_states,
        AssertionError,
    ),
    (
        "G2 alive from before the start accepted",
        "        if written <= started_mono_ns:\n",
        "        if False:\n",
        control_g2_written_after_start,
        AssertionError,
    ),
    (
        "G2 age unchecked",
        "        if now_mono_ns - written > ALIVE_MAX_AGE_S * NS_PER_S:\n",
        "        if False:\n",
        control_g2_age,
        AssertionError,
    ),
    (
        "G3 schema ahead tolerated",
        "        if self.schema_version is not None and self.schema_version > self.schema_to:\n",
        "        if False:\n",
        control_g3_ahead,
        AssertionError,
    ),
    (
        "G3 writer unchecked",
        "        if self.writer_open and self.schema_version == self.schema_to:\n",
        "        if self.schema_version == self.schema_to:\n",
        control_g3_ahead,
        AssertionError,
    ),
    (
        "G4 offset bound inclusive",
        "abs(self.offset_ms) >= CLOCK_OFFSET_LIMIT_MS",
        "abs(self.offset_ms) > CLOCK_OFFSET_LIMIT_MS",
        control_g4_offset,
        AssertionError,
    ),
    (
        "G4 account read unchecked",
        "        return self.account_read or not self.key_exists\n",
        "        return True\n",
        control_g4_account,
        AssertionError,
    ),
    (
        "G4 only the first venue",
        "        if all(row.healthy for row in self.venues):\n",
        "        if self.venues[0].healthy:\n",
        control_g4_every_venue,
        AssertionError,
    ),
    (
        "G5 durability violation tolerated",
        "        if self.durability_violation:\n",
        "        if False:\n",
        control_g5_durability,
        AssertionError,
    ),
    (
        "G5 protection unchecked",
        "        if self.sequence_complete and self.protection_verified:\n",
        "        if self.sequence_complete:\n",
        control_g5_needs_both,
        AssertionError,
    ),
    (
        "G6 groups unchecked",
        "        if self.hub_ready and self.ready_groups == USER_GROUPS:\n",
        "        if self.hub_ready:\n",
        control_g6_groups,
        AssertionError,
    ),
    (
        "G7 any answer passes",
        "        if self.healthz_status == HEALTHZ_OK:\n",
        "        if self.healthz_status is not None:\n",
        control_g7_only_200,
        AssertionError,
    ),
    (
        "G8 passes before its window ends",
        "        if now_mono_ns - started_mono_ns >= ReleaseGate.G8.deadline_s * NS_PER_S:\n",
        "        if True:\n",
        control_g8_window,
        AssertionError,
    ),
    (
        "observation type unchecked",
        "    if type(observation) is not _OBSERVATIONS[gate]:\n",
        "    if False:\n",
        control_judge_refuses_other_gate_type,
        _NOT_RAISED,
    ),
    (
        "time reversal accepted",
        "    if now_mono_ns < started_mono_ns:\n",
        "    if False:\n",
        control_judge_refuses_time_reversal,
        _NOT_RAISED,
    ),
    (
        "future core.alive accepted",
        "        if written > now_mono_ns:\n",
        "        if False:\n",
        control_g2_refuses_future_alive,
        _NOT_RAISED,
    ),
    (
        "foreign crash times accepted",
        "        if crashes and (crashes[0] < started_mono_ns or crashes[-1] > now_mono_ns):\n",
        "        if False:\n",
        control_g8_refuses_foreign_crash,
        _NOT_RAISED,
    ),
    (
        "PENDING applied as a failure",
        "    if judgement.verdict is GateVerdict.PENDING:\n",
        "    if False:\n",
        control_step_pending_changes_nothing,
        AssertionError,
    ),
    (
        "judgement of another gate applied",
        " or judgement.gate is not gate",
        "",
        control_step_refuses_wrong_gate,
        _NOT_RAISED,
    ),
)


def _mutant(old: str, new: str) -> ModuleType:
    source = _SOURCE.read_text(encoding="utf-8")
    assert source.count(old) == 1, old
    module = ModuleType("release_gates_mutant")
    code = compile(source.replace(old, new), str(_SOURCE), "exec")
    exec(code, module.__dict__)  # noqa: S102 - the in-memory mutant
    return module


@pytest.mark.parametrize(
    ("old", "new", "control", "red"),
    [row[1:] for row in _MUTANTS],
    ids=[row[0] for row in _MUTANTS],
)
def test_mutant_turns_its_control_red(
    old: str, new: str, control: Callable[[Any], None], red: type[BaseException]
) -> None:
    control(real)
    with pytest.raises(red):
        control(_mutant(old, new))


def test_unmutated_copy_passes_every_control() -> None:
    """The mutant loader itself changes nothing: an identical copy is GREEN on every control."""
    copy = _mutant("def step(", "def step(")
    assert copy is not real
    for control in _CONTROLS:
        control(copy)


# --- constants and mirrors ------------------------------------------------------------------------


def test_deadlines_come_from_release_model() -> None:
    assert {gate: gate.deadline_s for gate in GATE_ORDER} == _DEADLINE_S
    tree = ast.parse(_SOURCE.read_bytes(), filename=str(_SOURCE))
    literals = {
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant) and type(node.value) is int
    }
    assert not literals & {30, 120}
    assert (real.ALIVE_MAX_AGE_S, real.CLOCK_OFFSET_LIMIT_MS, real.CRASH_WINDOW_S) == (
        60,
        1000,
        600,
    )
    assert real.NS_PER_S == S


def test_verdicts_and_failures_are_closed_sets() -> None:
    assert [member.value for member in real.GateVerdict] == ["PASS", "PENDING", "FAIL"]
    assert [member.value for member in real.GateFailure] == [
        "DEADLINE",
        "SELFCHECK_FAILED",
        "CORE_HALTED",
        "SCHEMA_AHEAD",
        "EXCHANGE_FAULT",
        "DURABILITY_VIOLATION",
        "CRASH_LIMIT",
    ]


def test_core_start_state_mirrors_recon_start_state() -> None:
    mirror = {member.name: member.value for member in real.CoreStartState}
    assert set(mirror) == {"WAITING", "RUNNING", "DEGRADED", "HALTED"}
    recon = {member.name: member.value for member in StartState}
    assert mirror.items() <= recon.items()


def test_user_groups_are_the_four_groups_of_contract_family() -> None:
    assert real.USER_GROUPS == _FOUR_GROUPS
    assert {family.user_group for family in ContractFamily} - real.USER_GROUPS == {"unknown"}


def test_no_g0_and_one_observation_per_gate() -> None:
    assert [gate.value for gate in GATE_ORDER] == [f"G{n}" for n in range(1, 9)]
    for gate in GATE_ORDER:
        assert type(_passing(real, gate)).__name__ == f"{gate.value}Observation"
    assert not hasattr(real, "G0Observation")


# --- refusals -------------------------------------------------------------------------------------

_BAD_BOOLS: Final = (1, 0, None, "True", 1.0)
_BAD_INTS: Final = (True, 1.0, "1", None)


@pytest.mark.parametrize("bad", _BAD_BOOLS)
def test_native_bool_facts_are_required(bad: object) -> None:
    builders: tuple[Callable[[], object], ...] = (
        lambda: real.G1Observation(services_started=bad, selfcheck_exit=0),  # type: ignore[arg-type]
        lambda: real.G3Observation(writer_open=bad, schema_version=7, schema_to=7),  # type: ignore[arg-type]
        lambda: _row(real, time_read=bad),
        lambda: _row(real, key_exists=bad),
        lambda: _row(real, account_read=bad),
        lambda: _g5(real, sequence_complete=bad),  # type: ignore[arg-type]
        lambda: _g5(real, protection_verified=bad),  # type: ignore[arg-type]
        lambda: _g5(real, exchange_fault=bad),  # type: ignore[arg-type]
        lambda: _g5(real, durability_violation=bad),  # type: ignore[arg-type]
        lambda: real.G6Observation(hub_ready=bad, ready_groups=_FOUR_GROUPS),  # type: ignore[arg-type]
    )
    for build in builders:
        with pytest.raises(TypeError, match=r" must be a native bool$"):
            build()


@pytest.mark.parametrize("bad", _BAD_INTS)
def test_native_integer_facts_are_required(bad: Any) -> None:
    required: tuple[Callable[[], object], ...] = (
        lambda: real.G3Observation(writer_open=True, schema_version=7, schema_to=bad),
        lambda: real.G8Observation(crash_mono_ns=(bad,)),
        lambda: real.crashes_in_window((bad,)),
        lambda: _judge(real, ReleaseGate.G1, _waiting(real, ReleaseGate.G1), bad),
        lambda: _judge(real, ReleaseGate.G1, _waiting(real, ReleaseGate.G1), START, bad),
        lambda: real.crashes_in_window((), window_ns=bad),
    )
    # None is these facts' "not observed yet"; every other non-native value is refused.
    optional: tuple[Callable[[], object], ...] = (
        lambda: real.G1Observation(services_started=True, selfcheck_exit=bad),
        lambda: real.G2Observation(
            alive_written_mono_ns=bad, start_state=real.CoreStartState.RUNNING
        ),
        lambda: real.G3Observation(writer_open=True, schema_version=bad, schema_to=7),
        lambda: _row(real, offset_ms=bad),
        lambda: real.G7Observation(healthz_status=bad),
    )
    for build in required if bad is None else required + optional:
        with pytest.raises((TypeError, ValueError), match=r"native"):
            build()


def test_negative_and_out_of_range_integers_are_refused() -> None:
    with pytest.raises(ValueError, match=r"non-negative"):
        real.G3Observation(writer_open=True, schema_version=-1, schema_to=7)
    with pytest.raises(ValueError, match=r"non-negative"):
        real.G3Observation(writer_open=True, schema_version=7, schema_to=-1)
    with pytest.raises(ValueError, match=r"non-negative"):
        _g2(real, -1, "RUNNING")
    with pytest.raises(ValueError, match=r"non-negative"):
        real.G8Observation(crash_mono_ns=(-1,))
    with pytest.raises(ValueError, match=r"non-negative"):
        _judge(real, ReleaseGate.G1, _waiting(real, ReleaseGate.G1), START, -1)
    for status in (99, 600, 0, -200):
        with pytest.raises(ValueError, match=r"HTTP status"):
            real.G7Observation(healthz_status=status)
    for window in (0, -1):
        with pytest.raises(ValueError, match=r"positive native integer"):
            real.crashes_in_window((), window_ns=window)


def test_g2_refusals() -> None:
    with pytest.raises(TypeError, match=r"CoreStartState"):
        real.G2Observation(alive_written_mono_ns=START, start_state="RUNNING")  # type: ignore[arg-type]
    with pytest.raises(TypeError, match=r"CoreStartState"):
        real.G2Observation(alive_written_mono_ns=START, start_state=StartState.RUNNING)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match=r"together"):
        real.G2Observation(alive_written_mono_ns=START, start_state=None)
    with pytest.raises(ValueError, match=r"together"):
        real.G2Observation(alive_written_mono_ns=None, start_state=real.CoreStartState.RUNNING)


def test_g4_refusals() -> None:
    with pytest.raises(ValueError, match=r"^venues must hold one row per venue$"):
        real.G4Observation(venues=(_row(real), _row(real, offset_ms=1)))
    for rows in (
        (),
        (_row(real, VenueId.BYBIT),),
        (_row(real, VenueId.OKX), _row(real, VenueId.KRAKEN)),
    ):
        with pytest.raises(ValueError, match=r"^the Binance row is required$"):
            real.G4Observation(venues=rows)
    with pytest.raises(TypeError, match=r"^venues must be a tuple$"):
        real.G4Observation(venues=[_row(real)])  # type: ignore[arg-type]
    for foreign in ({"venue": VenueId.BINANCE}, None, real.G7Observation(healthz_status=200)):
        with pytest.raises(TypeError, match=r"^venues must contain only VenueClockRow rows$"):
            real.G4Observation(venues=(_row(real), foreign))  # type: ignore[arg-type]
    for venue in ("BINANCE", None, ReleaseGate.G1):
        with pytest.raises(TypeError, match=r"^venue must be a VenueId$"):
            _row(real, venue)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match=r"exactly when the venue time was read"):
        _row(real, offset_ms=None)
    with pytest.raises(ValueError, match=r"exactly when the venue time was read"):
        _row(real, time_read=False, account_read=False)
    with pytest.raises(ValueError, match=r"^an account read requires a key$"):
        _row(real, key_exists=False)


def test_g6_refusals() -> None:
    with pytest.raises(TypeError, match=r"^ready_groups must be a frozenset$"):
        real.G6Observation(hub_ready=True, ready_groups=set(_FOUR_GROUPS))  # type: ignore[arg-type]
    with pytest.raises(TypeError, match=r"^ready_groups must be a frozenset$"):
        real.G6Observation(hub_ready=True, ready_groups=tuple(_FOUR_GROUPS))  # type: ignore[arg-type]
    for name in ("unknown", "COIN_M", "coin-m", ""):
        with pytest.raises(ValueError, match=r"only the user contract groups"):
            real.G6Observation(hub_ready=True, ready_groups=_FOUR_GROUPS | {name})
    for member in (ContractFamily.TRADIFI_PERPETUAL, 4, None):
        with pytest.raises(TypeError, match=r"only native str names"):
            real.G6Observation(hub_ready=True, ready_groups=frozenset({member}))  # type: ignore[arg-type]


def test_g8_refusals() -> None:
    with pytest.raises(TypeError, match=r"^crash_mono_ns must be a tuple$"):
        real.G8Observation(crash_mono_ns=[START])  # type: ignore[arg-type]
    with pytest.raises(ValueError, match=r"ordered, oldest first"):
        real.G8Observation(crash_mono_ns=(START + 2, START + 1))
    with pytest.raises(TypeError, match=r"^crash_mono_ns must be a tuple$"):
        real.crashes_in_window([1, 2])  # type: ignore[arg-type]
    with pytest.raises(ValueError, match=r"ordered, oldest first"):
        real.crashes_in_window((2, 1))


def test_judge_refuses_a_gate_that_is_not_a_release_gate() -> None:
    for gate in ("G1", None, 1, real.GateVerdict.PASS):
        with pytest.raises(TypeError, match=r"^gate must be a ReleaseGate$"):
            _judge(real, gate, _waiting(real, ReleaseGate.G1), START)  # type: ignore[arg-type]
    with pytest.raises(TypeError, match=r"^gate G1 takes a G1Observation$"):
        _judge(real, ReleaseGate.G1, {"services_started": True, "selfcheck_exit": 0}, START)


def test_judgement_invariants() -> None:
    verdict, failure = real.GateVerdict, real.GateFailure

    def build(**changes: Any) -> object:
        values: dict[str, Any] = {"gate": ReleaseGate.G8, "verdict": verdict.PASS, "failure": None}
        return real.GateJudgement(**{**values, **changes})

    assert build() == real.GateJudgement(gate=ReleaseGate.G8, verdict=verdict.PASS, failure=None)
    limit = r"^CRASH_LIMIT is the failure of a crash count at the limit$"
    exact = r"^failure is set exactly when the verdict is FAIL$"
    refused_values: tuple[tuple[dict[str, Any], str], ...] = (
        ({"verdict": verdict.FAIL}, exact),
        ({"failure": failure.DEADLINE}, exact),
        ({"verdict": verdict.PENDING, "failure": failure.DEADLINE}, exact),
        ({"gate": ReleaseGate.G7, "crashes_in_10m": 1}, r"^only G8 counts crashes$"),
        ({"crashes_in_10m": 3}, limit),
        ({"verdict": verdict.FAIL, "failure": failure.DEADLINE, "crashes_in_10m": 3}, limit),
        ({"verdict": verdict.FAIL, "failure": failure.CRASH_LIMIT, "crashes_in_10m": 2}, limit),
        ({"crashes_in_10m": -1}, r"non-negative native integer$"),
        ({"crashes_in_10m": True}, r"non-negative native integer$"),
    )
    for changes, message in refused_values:
        with pytest.raises(ValueError, match=message):
            build(**changes)
    refused_types: tuple[dict[str, Any], ...] = (
        {"gate": "G8"},
        {"verdict": "PASS"},
        {"verdict": verdict.FAIL, "failure": "DEADLINE"},
    )
    for changes in refused_types:
        with pytest.raises(TypeError, match=r" must be a "):
            build(**changes)


def test_step_type_refusals() -> None:
    progress = _activation()
    pending = _judge(real, ReleaseGate.G1, _waiting(real, ReleaseGate.G1), START)
    with pytest.raises(TypeError, match=r"^progress must be ReleaseProgress$"):
        real.step(None, ReleaseGate.G1, pending, previous_schema_supported=True)  # type: ignore[arg-type]
    with pytest.raises(TypeError, match=r"^judgement must be a GateJudgement$"):
        real.step(progress, ReleaseGate.G1, real.GateVerdict.PASS, previous_schema_supported=True)  # type: ignore[arg-type]
    for bad in _BAD_BOOLS:
        with pytest.raises(TypeError, match=r"^previous_schema_supported must be a native bool$"):
            real.step(progress, ReleaseGate.G1, pending, previous_schema_supported=bad)  # type: ignore[arg-type]
    with pytest.raises(ReleaseRefusalError) as refused:
        real.step(progress, "G1", pending, previous_schema_supported=True)  # type: ignore[arg-type]
    assert refused.value.code is ReleaseRefusalCode.GATE_ORDER


def test_observations_and_judgements_are_frozen() -> None:
    observation = _passing(real, ReleaseGate.G5)
    with pytest.raises(AttributeError):
        observation.exchange_fault = True
    judgement = _judge(real, ReleaseGate.G5, observation, START)
    with pytest.raises(AttributeError):
        judgement.verdict = real.GateVerdict.FAIL
    build: Any = real.G5Observation
    facts = (True, True, False, False)
    with pytest.raises(TypeError, match=r"positional"):
        build(*facts)
    with pytest.raises(TypeError, match=r"missing 2 required keyword-only arguments"):
        build(sequence_complete=True, protection_verified=True)


# --- purity ---------------------------------------------------------------------------------------


def test_release_gates_is_pure() -> None:
    tree = ast.parse(_SOURCE.read_bytes(), filename=str(_SOURCE))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".", 1)[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".", 1)[0])
    assert imported == {"dataclasses", "enum", "types", "typing", "trader_domain"}
    names = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}
    assert not names & {"open", "time", "datetime", "print", "input"}
