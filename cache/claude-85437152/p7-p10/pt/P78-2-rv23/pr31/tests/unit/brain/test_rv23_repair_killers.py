"""Reviewer killer tests (P78-2 rv23) for the PR #31 C24 repair-permission survivors."""

from __future__ import annotations

from tests.unit.brain import record_builders as old
from trader.agent.brain.cycle import BrainCycleEngine
from trader_domain.brain_outputs import Abstain
from trader_domain.brain_records import CheckStatus
from trader_domain.brain_wire import BrainReason, CallOutcome

MESSAGE = "forecast.direction: field required"


def _row(message: str, **result: object) -> object:
    return old.ai_call(
        result=old.call_result(**result),
        check=CheckStatus.ABSTAIN,
        check_reason=BrainReason.INVALID_OUTPUT,
        check_message=message,
    )


def test_repair_permission_is_attempt_zero_only() -> None:
    """P1: attempt 1 never earns a repair message, whatever the engine loop does."""
    parsed = Abstain(BrainReason.INVALID_OUTPUT, MESSAGE)
    assert BrainCycleEngine._repair_message(parsed, _row(MESSAGE), 0) == MESSAGE
    assert BrainCycleEngine._repair_message(parsed, _row(MESSAGE), 1) is None


def test_repair_permission_needs_the_recorded_check_message() -> None:
    """P3: the journaled check message must equal the parser's message."""
    parsed = Abstain(BrainReason.INVALID_OUTPUT, MESSAGE)
    assert BrainCycleEngine._repair_message(parsed, _row("another message"), 0) is None
