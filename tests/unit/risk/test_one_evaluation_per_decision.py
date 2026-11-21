"""ONE-EVALUATION-AND-YIELD-20261121: one native PAPER decision evaluates its inputs once.

Measured DIAG-EVAL-e40aafc8-B (x86): one decision ran the risk evaluation three times on the
event loop (the judge, the context capture's check and cited_record, all on the judge's same
operands; 375 of 505 ms) and twice more at its commit (the scoped replay and a second unscoped
replay for the reservation spec). Now the judge evaluates once on the loop, and the commit
replays the stored context once from its exact bytes before any write: that replay is the
boundary check, so a count of zero there is RED too.
"""

from __future__ import annotations

import asyncio
import threading
from typing import TYPE_CHECKING

from tests.unit.risk.test_native_paper_prepared_entry import _native_case, financial_case
from trader_domain import risk_evaluate

if TYPE_CHECKING:
    import pytest

    from tests.unit.risk.test_native_paper_prepared_entry import _FinancialCase
    from trader_domain.risk_ports import GateAnswer

# The imported fixture retains the original audited Core rows and functional waits.
__all__ = ["financial_case"]


def test_a_native_decision_evaluates_once_on_the_loop_and_replays_once_at_its_commit(
    financial_case: _FinancialCase, monkeypatch: pytest.MonkeyPatch
) -> None:
    threads: list[int] = []
    original = risk_evaluate._evaluate_increasing

    def counted(*args: object, **kwargs: object) -> GateAnswer:
        threads.append(threading.get_ident())
        return original(*args, **kwargs)  # type: ignore[arg-type]

    async def scenario() -> tuple[int, GateAnswer]:
        async with _native_case(financial_case) as (_, _repository, engine, intent):
            monkeypatch.setattr(risk_evaluate, "_evaluate_increasing", counted)
            answer = await engine.evaluate(intent)
            monkeypatch.setattr(risk_evaluate, "_evaluate_increasing", original)
            return threading.get_ident(), answer

    loop_thread, answer = asyncio.run(scenario())
    assert answer.approval is not None
    on_loop = [ident for ident in threads if ident == loop_thread]
    assert len(on_loop) == 1
    assert len(threads) - len(on_loop) == 1
