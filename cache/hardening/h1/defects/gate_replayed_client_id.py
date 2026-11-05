"""H1 DEFECT reproducer: sbox gate.write signs and sends a placement whose client id it already
journaled (SENT, or FAULT with an unknown outcome): two POSTs with one client id.

Not collected by pytest (lives under .cache). Linux only (the gate journal uses O_NOFOLLOW).
Run from the repository root:

    PYTHONPATH=src:. python .cache/hardening/h1/defects/gate_replayed_client_id.py

Exit status: 1 while the defect is present ("DEFECT REPRODUCED"), 0 once it is fixed.
Owner: the SafeBox gate (si-design SI5, src/trader_safebox/gate); an HSI2 finding (si-design
PLAN.md:3191 "A replayed client id"), found by P5 H1. Not a P5 file.

Product code: src/trader_safebox/gate/server.py GateWrite._limits (about line 465) consults the
journal only for cancels (may_be_live / outcome_unknown); a PLACE is never checked against the
journal, so GateWrite._handle (about line 552) writes a second INTENT row and the dispatcher sends
the same newClientOrderId again. Expected (si-design PLAN.md:3191, HSI2 "A replayed client id";
si-design PLAN.md:431 gate/ "no automatic retry"; P5 PLAN H1 AMENDMENT 5 "refused-then-resent"): a placement
whose client id has a journal placement row in any state but NOT_SENT is refused before anything
is signed (zero bytes, no row). Actual: SENT twice (dispatcher called twice). Today only
risk-reducing placements pass the SI5 stub guard, so the duplicate is a reduce-only close; once
SI6 admits entries it is a second exposure-carrying order for one intent if core (or anything
holding sbox.sock as core) re-sends a frame, because Binance documents newClientOrderId as unique
among OPEN orders only, so a reused id of a CLOSED order may be accepted (docs/research/binance.md
:61 and :157, BX-DC-03 / BX-PROBE-02: RV, not verified on the venue).
"""

import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]

from tests.safebox.gate.fakes import (  # noqa: E402
    BOOT_A,
    ReducingGuard,
    make_gate,
    own_id,
    reduce_close,
)
from trader_safebox import wire  # noqa: E402
from trader_safebox.gate.server import Undelivered  # noqa: E402
from trader_safebox.wire import FaultPhase, GateOutcomeKind  # noqa: E402


def again(request: wire.WriteRequest, request_id: str) -> wire.WriteRequest:
    fields = {name: getattr(request, name) for name in request.__dataclass_fields__}
    fields["request_id"] = request_id
    return wire.WriteRequest(**fields)


def main() -> int:
    with tempfile.TemporaryDirectory() as directory:
        gate = make_gate(Path(directory) / "sent", guard=ReducingGuard())
        request = reduce_close(own_id("cls", 1))
        first = gate.pipeline.handle(request, role="core")
        second = gate.pipeline.handle(again(request, "REQ2"), role="core")
        sent = len(gate.dispatcher.sent)
        print("after SENT:", first.outcome.value, second.outcome.value, "sends =", sent)

        gate = make_gate(Path(directory) / "fault", guard=ReducingGuard())
        gate.dispatcher.answer = Undelivered(FaultPhase.READ)
        request = reduce_close(own_id("cls", 3))
        gate.pipeline.handle(request, role="core")
        status = gate.journal.status(request.client_id, BOOT_A).kind.value
        replay = gate.pipeline.handle(again(request, "REQ2"), role="core")
        unknown_sends = len(gate.dispatcher.sent)
        print(
            "after FAULT(READ), status", status, "-> replay", replay.outcome.value,
            "sends =", unknown_sends,
        )
    reproduced = sent == 2 and second.outcome is GateOutcomeKind.SENT and unknown_sends == 2
    print("DEFECT REPRODUCED" if reproduced else "defect not present")
    return 1 if reproduced else 0


if __name__ == "__main__":
    raise SystemExit(main())
