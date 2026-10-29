"""Verifier probe: the reviewer's F2 cases on head 14a33ea01 (run with the worktree on PYTHONPATH)."""

from tests.unit.learn.test_adapt import changed, in_state, proposal, state_move
from trader_domain.learn_adapt import (
    Direction,
    LearnLayer,
    RuleState,
    apply_change,
    classify_change,
)

CASES = [
    ("THROTTLED->ACTIVE with gate", RuleState.THROTTLED, RuleState.ACTIVE, "gate"),
    ("THROTTLED->ACTIVE without gate", RuleState.THROTTLED, RuleState.ACTIVE, None),
    ("OFF->THROTTLED with gate", RuleState.OFF, RuleState.THROTTLED, "gate"),
    ("OFF->PROBATION with gate", RuleState.OFF, RuleState.PROBATION, "gate"),
    ("OFF->ACTIVE with gate", RuleState.OFF, RuleState.ACTIVE, "gate"),
    ("PROBATION->ACTIVE without gate", RuleState.PROBATION, RuleState.ACTIVE, None),
]
for title, old, new, gate in CASES:
    current = in_state(old)
    payload = state_move(old, new)
    direction = classify_change(payload)
    p = proposal(payload, LearnLayer.RULE_STATE, direction, before_hash=current.digest())
    p = changed(p, gate_verdict_ref=gate)
    try:
        result = apply_change(current, p)
        cell = result.manifest.cells[0]
        print(f"{title}: ACCEPTED ({direction.value}) -> {cell.state.value} {cell.m_state}")
    except ValueError as error:
        print(f"{title}: REFUSED ({direction.value}) -> {error}")
assert Direction.LOOSEN is classify_change(state_move(RuleState.OFF, RuleState.THROTTLED))
