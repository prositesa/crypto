"""VALIDATE-AT-BOUNDARY-20261121: the synchronous risk judge is one financial job.

The actual ``RiskEngine._judge`` runs on a recording stand-in for its body: inside the judge
each distinct durable byte string is built (validated) once, so the decision context's own
to_bytes/from_bytes/cited_record round trips reuse one validation of the native source
(tests/unit/paper/test_financial_job_scope.py proves a job validates each cut once and never
skips the check). The entries end with the judge: a later use outside it validates again.
RED if the judge stops entering the scope.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import TYPE_CHECKING, cast

from trader.risk.engine import RiskEngine
from trader_domain.financial_job_scope import once_by_bytes

if TYPE_CHECKING:
    from trader.risk.engine import PreviewPacket
    from trader.risk.memory_store import AdmissionStamp
    from trader_domain.risk_intent import TradeIntent


def test_the_judge_validates_each_durable_byte_string_once_and_only_inside_itself() -> None:
    builds: list[str] = []

    def body(*_operands: object) -> str:
        for _use in ("to_bytes", "from_bytes", "cited_record"):
            once_by_bytes("judge-probe", b"durable source", lambda: builds.append("validated"))
        return "unit"

    owner = SimpleNamespace(_judge_in_scope=body)
    step = RiskEngine._judge(
        cast("RiskEngine", owner),
        cast("TradeIntent", "intent"),
        cast("PreviewPacket", "packet"),
        cast("AdmissionStamp", "stamp"),
    )
    assert cast("object", step) == "unit"
    assert builds == ["validated"]
    body()
    assert builds == ["validated"] * 4
