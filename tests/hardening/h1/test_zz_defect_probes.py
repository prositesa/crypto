"""TEMPORARY H1 defect probes (never committed): each passes only while its defect exists."""

import threading
from pathlib import Path

from tests.safebox.gate.fakes import (
    BOOT_A,
    ReducingGuard,
    cancel,
    make_gate,
    own_id,
    reduce_close,
)
from trader_safebox import wire
from trader_safebox.gate.journal import Journal, WriteAction, WriteKey, WriteState
from trader_safebox.gate.server import Undelivered
from trader_safebox.wire import FaultPhase, GateOutcomeKind


def _again(request: wire.WriteRequest, request_id: str) -> wire.WriteRequest:
    fields = {name: getattr(request, name) for name in request.__dataclass_fields__}
    fields["request_id"] = request_id
    return wire.WriteRequest(**fields)


def test_probe_a_placed_client_id_is_signed_and_sent_again(tmp_path: Path) -> None:
    gate = make_gate(tmp_path, guard=ReducingGuard())
    request = reduce_close(own_id("cls", 1))
    first = gate.pipeline.handle(request, role="core")
    second = gate.pipeline.handle(_again(request, "REQ2"), role="core")
    assert first.outcome is GateOutcomeKind.SENT
    assert second.outcome is GateOutcomeKind.SENT
    assert len(gate.dispatcher.sent) == 2  # DEFECT: two POSTs with one client id


def test_probe_an_unknown_outcome_client_id_is_sent_again(tmp_path: Path) -> None:
    gate = make_gate(tmp_path / "g", guard=ReducingGuard())
    gate.dispatcher.answer = Undelivered(FaultPhase.READ)
    request = reduce_close(own_id("cls", 3))
    first = gate.pipeline.handle(request, role="core")
    assert first.outcome is GateOutcomeKind.FAULT
    status = gate.journal.status(request.client_id, BOOT_A)
    assert status.kind.value == "UNKNOWN"
    second = gate.pipeline.handle(_again(request, "REQ2"), role="core")
    assert second.outcome is GateOutcomeKind.FAULT
    assert len(gate.dispatcher.sent) == 2  # DEFECT: a possibly executed id sent again


class HeldJournal(Journal):
    """The first INTENT row write waits until released (the window between G13's check and
    its charge)."""

    def __init__(self, *args: object, **kwargs: object) -> None:
        super().__init__(*args, **kwargs)  # type: ignore[arg-type]
        self.entered = threading.Event()
        self.release = threading.Event()
        self.armed = False

    def record(self, *args: object, **kwargs: object) -> None:
        if self.armed and args[2] is WriteState.INTENT:
            self.armed = False
            self.entered.set()
            assert self.release.wait(10)
        super().record(*args, **kwargs)  # type: ignore[arg-type]


def test_probe_the_cancel_rate_races_past_three_per_minute(tmp_path: Path) -> None:
    gate = make_gate(tmp_path / "g", guard=ReducingGuard())
    (tmp_path / "held").mkdir()
    held = HeldJournal(tmp_path / "held", boot_id=BOOT_A, clock=gate.clock)
    gate.pipeline._journal = held
    placed = own_id("ent", 7)
    held.record(
        WriteKey("BINANCE", "USD_M", "BTCUSDT", placed),
        "p",
        WriteState.SENT,
        action=WriteAction.PLACE,
    )
    for index in range(2):
        out = gate.pipeline.handle(cancel(placed, request_id=f"C{index}"), role="core")
        assert out.outcome is GateOutcomeKind.SENT
    held.armed = True
    results: list[object] = []

    def first() -> None:
        results.append(gate.pipeline.handle(cancel(placed, request_id="CA"), role="core").outcome)

    worker = threading.Thread(target=first)
    worker.start()
    assert held.entered.wait(10)
    second = gate.pipeline.handle(cancel(placed, request_id="CB"), role="core")
    held.release.set()
    worker.join(10)
    assert second.outcome is GateOutcomeKind.SENT
    assert results == [GateOutcomeKind.SENT]
    assert len(gate.dispatcher.sent) == 4  # DEFECT: 4 cancels of one id inside a minute
