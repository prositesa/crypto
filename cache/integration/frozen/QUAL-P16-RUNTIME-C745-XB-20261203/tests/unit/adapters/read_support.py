"""MV9/MV10/MV17/MV18 test rig: a loopback gate.read behind the read seam.

Every read the faces send goes through the REAL SafeBox read builder
(``trader_safebox.venues.build_read``: GET under a listed prefix or an exact READ row); a read it
refuses is answered REFUSED ALLOWLIST. An admitted read is answered by the test's handler with a
venue-shaped JSON body. Synthetic DATA controls, never SI5 interoperability or venue facts.
"""

import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field

from trader.adapters.base.gate_read import ReadRequest
from trader_domain.guard_wire import (
    GateOutcome,
    GateOutcomeKind,
    GateRefusal,
    GuardCode,
    RefusalKind,
    SentAnswer,
)
from trader_safebox.venues import AllowlistRefusedError, build_read
from trader_safebox.wire import Venue

type Handler = Callable[[str, Mapping[str, str]], tuple[int, object]]


def bybit_list(rows: Sequence[Mapping[str, object]], cursor: str = "") -> dict[str, object]:
    return {
        "retCode": 0,
        "retMsg": "OK",
        "result": {"category": "linear", "list": list(rows), "nextPageCursor": cursor},
        "retExtInfo": {},
        "time": 1,
    }


def fixed(body: object, status: int = 200) -> Handler:
    """A handler that answers every read with one body."""

    def handler(_target: str, _params: Mapping[str, str]) -> tuple[int, object]:
        return status, body

    return handler


def okx_data(rows: Sequence[Mapping[str, object]], code: str = "0") -> dict[str, object]:
    return {"code": code, "msg": "", "data": list(rows)}


@dataclass
class LoopbackReader:
    handler: Handler
    calls: list[ReadRequest] = field(default_factory=list)
    refused: list[str] = field(default_factory=list)
    foreign: bool = False

    async def read(self, request: ReadRequest, *, deadline_ns: int) -> GateOutcome:
        assert deadline_ns > 0
        self.calls.append(request)
        try:
            build_read(Venue(request.venue.value), request.segment, request.target, request.params)
        except AllowlistRefusedError as error:
            self.refused.append(str(error))
            return GateOutcome(
                request_id=request.request_id,
                outcome=GateOutcomeKind.REFUSED,
                sent=None,
                refusal=GateRefusal(
                    code=GuardCode.ALLOWLIST, kind=RefusalKind.CATEGORICAL, retry_after_ms=None
                ),
                not_ready=None,
                fault_phase=None,
            )
        status, body = self.handler(request.target, request.params)
        text = body if isinstance(body, str) else json.dumps(body)
        return GateOutcome(
            request_id="FOREIGN" if self.foreign else request.request_id,
            outcome=GateOutcomeKind.SENT,
            sent=SentAnswer(status=status, rate_headers={}, body=text, sign_ts=1),
            refusal=None,
            not_ready=None,
            fault_phase=None,
        )
