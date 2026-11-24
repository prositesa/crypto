"""ONE-EVALUATION-AND-YIELD-20261121: one native PAPER decision evaluates its inputs once.

Measured DIAG-EVAL-e40aafc8-B (x86): one approved decision ran the risk evaluation three times
on the event loop (the judge, the v3 capture's check and cited_record, all on the judge's same
operands; 375 of 505 ms) and twice more at its commit. Now the judge's evaluation is the only
one on the loop: binding the record and context of an executable native answer evaluates
nothing more (RED with the capture check or cited_record back), and the commit's replay of the
bound bytes is the one boundary check: it evaluates exactly once and reproduces the judge's
answer and record (a count of zero there would be RED too).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from tests.unit.risk.test_engine_evaluate import RELEASE, _clock_config
from tests.unit.risk.test_paper_native_engine_context import (
    _actual_stage,
    _NoRecapture,
    native_case,
)
from trader.risk.engine import RiskEngine, _View
from trader.risk.memory_store import MemoryRiskRepository
from trader_domain import risk_evaluate
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_replay import DecisionContextV3, decode_decision_context
from trader_domain.risk_reservations import empty_ledger

if TYPE_CHECKING:
    import pytest

    from tests.unit.risk.engine_support import EngineCase
    from trader_domain.risk_ports import GateAnswer

# The imported fixture reads one committed native cut (Linux Store) and keeps it unpublished.
__all__ = ["native_case"]


def test_an_approved_native_decision_binds_without_reevaluating_and_replays_once(
    native_case: EngineCase, monkeypatch: pytest.MonkeyPatch
) -> None:
    case, _stage = _actual_stage(native_case)
    intent, inputs, limits, state, derived, policy = case
    repository = MemoryRiskRepository(
        states=(state,), ledgers=(empty_ledger(RiskBook.PAPER),), clock_config=_clock_config()
    )
    snapshot = repository.read(RiskBook.PAPER)
    assert snapshot is not None
    view = _View(snapshot, inputs, limits, state, policy, snapshot.ledger)
    engine = RiskEngine(repository, _NoRecapture(), release_sha256=RELEASE)
    answer = risk_evaluate.evaluate(*case)
    assert answer.approval is not None
    evaluations: list[str] = []
    original = risk_evaluate._evaluate_increasing

    def counted(*args: object, **kwargs: object) -> GateAnswer:
        evaluations.append("evaluated")
        return original(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(risk_evaluate, "_evaluate_increasing", counted)
    record, binding, _context = engine._record_of(
        intent, view, derived, policy, answer, snapshot.stamp
    )
    assert evaluations == []
    assert binding is not None
    context = decode_decision_context(
        binding.context_bytes, expected_context_hash=binding.context_hash
    )
    assert type(context) is DecisionContextV3
    replayed = context.replay(
        expected_context_hash=binding.context_hash,
        expected_release_sha256=RELEASE,
        expected_record_bytes=record.to_json().encode("ascii"),
    )
    assert evaluations == ["evaluated"]
    assert replayed.answer == answer
    assert replayed.record == record
