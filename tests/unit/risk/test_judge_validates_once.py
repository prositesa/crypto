"""VALIDATE-AT-BOUNDARY-20261121 and ONE-EVALUATION-AND-YIELD-20261121: the risk judge.

The actual ``RiskEngine._judge`` runs on recording stand-ins for its three synchronous
stages (the evaluation, the approval verifier and the record). Each stage is one financial
job: inside it each distinct durable byte string is built (validated) once, so the decision
context's own to_bytes/from_bytes round trips reuse one validation of the native source
(tests/unit/paper/test_financial_job_scope.py proves a job validates each cut once and never
skips the check). Between the stages the judge yields one real tick to the event loop, so a
timer already due (the MD-08 loop-lag ticker) runs there and no single block holds the loop for
the whole judge. RED if a stage stops entering its scope, or if the yield between the stages is
removed or becomes asyncio.sleep(0) (which resumes the judge before the due timer).
"""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any, cast

from trader.risk.engine import RiskEngine, _Evaluated
from trader_domain.financial_job_scope import once_by_bytes

if TYPE_CHECKING:
    from trader.risk.engine import PreviewPacket
    from trader.risk.memory_store import AdmissionStamp
    from trader_domain.risk_intent import TradeIntent


def test_each_judge_stage_validates_once_inside_itself_with_one_yield_between() -> None:
    builds: list[str] = []
    events: list[str] = []
    placeholder = cast("Any", None)
    evaluated = _Evaluated(placeholder, None, None, placeholder, placeholder, 0)

    def stage_uses(name: str) -> None:
        for _use in ("to_bytes", "from_bytes", "record"):
            once_by_bytes("judge-probe", b"durable source", lambda: builds.append(name))

    def evaluation(*_operands: object) -> _Evaluated:
        stage_uses("evaluation")
        events.append("evaluation")
        return evaluated

    def record(_original: object, staged: object, *_operands: object) -> str:
        assert staged is evaluated
        stage_uses("record")
        events.append("record")
        return "unit"

    def verification(*_operands: object) -> None:
        events.append("verification")
        asyncio.get_running_loop().call_later(0, events.append, "second timer")

    owner = SimpleNamespace(
        _judge_evaluation=evaluation, _judge_verification=verification, _judge_record=record
    )

    async def scenario() -> object:
        # A timer already due when the evaluation ends (as the MD-08 loop-lag ticker is):
        # asyncio.sleep(0) would resume the judge before it; a real tick lets it run first.
        asyncio.get_running_loop().call_later(0, events.append, "timer")
        return await RiskEngine._judge(
            cast("RiskEngine", owner),
            cast("TradeIntent", "intent"),
            cast("PreviewPacket", "packet"),
            cast("AdmissionStamp", "stamp"),
        )

    assert asyncio.run(scenario()) == "unit"
    assert events == ["evaluation", "timer", "verification", "second timer", "record"]
    assert builds == ["evaluation", "record"]
    stage_uses("outside")
    assert builds == ["evaluation", "record", "outside", "outside", "outside"]


def test_a_final_evaluation_stage_is_returned_without_a_record_stage() -> None:
    """A fault, refusal or reduction from the evaluation stage is the judge's answer as is."""

    def record(*_operands: object) -> str:
        raise AssertionError("no record stage after a final evaluation-stage answer")

    owner = SimpleNamespace(
        _judge_evaluation=lambda *_operands: "plain",
        _judge_verification=record,
        _judge_record=record,
    )
    step = asyncio.run(
        RiskEngine._judge(
            cast("RiskEngine", owner),
            cast("TradeIntent", "intent"),
            cast("PreviewPacket", "packet"),
            cast("AdmissionStamp", "stamp"),
        )
    )
    assert cast("object", step) == "plain"
