"""H1 DEFECT reproducer: a GUARD.RATE-limited retry racing the original passes the gate's G13
check twice: the "at most 3 cancels per client id a minute" cap (and any G13 bucket) is a
check-then-charge race across gate.write threads.

Not collected by pytest (lives under .cache). Linux only (gate journal). Run from the repository
root:

    PYTHONPATH=src:. python .cache/hardening/h1/defects/gate_cancel_rate_race.py

Exit status: 1 while the defect is present ("DEFECT REPRODUCED"), 0 once it is fixed.
Owner: the SafeBox gate (si-design SI5, src/trader_safebox/gate); a G13 / HSI2 finding (HSI2
"Starving protection of rate budget", si-design PLAN.md:3195), found by P5 H1. Not a P5 file.

Product code: src/trader_safebox/gate/server.py GateWrite._handle: ``self._limits`` (RateBook.check
and check_cancel_rate, each under the RateBook lock, about line 561) runs before
``_journaled_basis`` (the journal row write(2), about line 584) and only ``_send`` charges the
bucket (RateBook.charge, about line 608). Nothing holds the decision across that window, so two
gate.write threads for the same client id both see the old count. GateWrite is documented
"thread safe" and the sbox.sock server serves each connection on its own thread.
Scenario: 2 cancels of one own id already sent; a third (A) passes the check and is held in its
journal write; a racing fourth (B) passes the same check, is charged and sent; A continues.
Expected (si-design PLAN.md:637, G13 RATE: "At most 3 cancels per client id a minute"; a
GUARD.RATE race refusal for B): 3 sends, B REFUSED GUARD.RATE with zero bytes. Actual: 4 sends
inside the minute. The same window applies to the ORDERS buckets of placements (core's 35%/50%
shares). Severity: the overshoot is bounded by the number of concurrent gate.write threads; it
is a rate-cap breach, not a duplicate exposure.
"""

import sys
import tempfile
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]

from tests.safebox.gate.fakes import BOOT_A, ReducingGuard, cancel, make_gate, own_id  # noqa: E402
from trader_safebox.gate.journal import Journal, WriteAction, WriteKey, WriteState  # noqa: E402
from trader_safebox.wire import GateOutcomeKind  # noqa: E402

WAIT_S = 10


class HeldJournal(Journal):
    """When armed, the next INTENT row waits until released: the window between G13's check
    and its charge (only the test's threads are involved; no sleep)."""

    def __init__(self, *args: object, **kwargs: object) -> None:
        super().__init__(*args, **kwargs)  # type: ignore[arg-type]
        self.entered = threading.Event()
        self.release = threading.Event()
        self.armed = False

    def record(self, *args: object, **kwargs: object) -> None:
        if self.armed and args[2] is WriteState.INTENT:
            self.armed = False
            self.entered.set()
            self.release.wait(WAIT_S)
        super().record(*args, **kwargs)  # type: ignore[arg-type]


def main() -> int:
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        gate = make_gate(root / "gate", guard=ReducingGuard())
        (root / "held").mkdir()
        held = HeldJournal(root / "held", boot_id=BOOT_A, clock=gate.clock)
        gate.pipeline._journal = held  # noqa: SLF001 - the reproducer's seam
        placed = own_id("ent", 7)
        held.record(
            WriteKey("BINANCE", "USD_M", "BTCUSDT", placed),
            "p",
            WriteState.SENT,
            action=WriteAction.PLACE,
        )
        for index in range(2):
            gate.pipeline.handle(cancel(placed, request_id=f"C{index}"), role="core")
        held.armed = True
        racing: list[GateOutcomeKind] = []
        worker = threading.Thread(
            target=lambda: racing.append(
                gate.pipeline.handle(cancel(placed, request_id="CA"), role="core").outcome
            )
        )
        worker.start()
        held.entered.wait(WAIT_S)
        second = gate.pipeline.handle(cancel(placed, request_id="CB"), role="core")
        held.release.set()
        worker.join(WAIT_S)
        sends = len(gate.dispatcher.sent)
    print("A:", racing, "B:", second.outcome.value, "cancel sends inside one minute =", sends)
    reproduced = sends == 4 and second.outcome is GateOutcomeKind.SENT
    print("DEFECT REPRODUCED" if reproduced else "defect not present")
    return 1 if reproduced else 0


if __name__ == "__main__":
    raise SystemExit(main())
