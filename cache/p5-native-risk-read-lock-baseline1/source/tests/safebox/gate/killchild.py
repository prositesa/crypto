"""A gate.write child that stops at one named step and waits to be killed with SIGKILL.

Run as ``python -I tests/safebox/gate/killchild.py <journal dir> <step> <client id>``; it prints
READY when it reached the step (never product code; only test_si5c_system.py starts it).
Steps: ``before_row`` (after the guard, before any journal row), ``intent`` (the INTENT row is
written, nothing signed), ``hold`` (the WAITING_CLOCK row of a held close), ``in_send`` (the
request is being sent), ``answered`` (the venue answered, before the closing row) and ``closed``
(the SENT row is written).
"""

import sys
import threading
from pathlib import Path

from trader_safebox import venues, wire
from trader_safebox.codes import GuardCode
from trader_safebox.gate.clock import ExchangeClocks
from trader_safebox.gate.journal import Journal, WriteAction, WriteKey, WriteState
from trader_safebox.gate.server import Delivered, GateWrite, NoView, RiskIncreasingRefused
from trader_safebox.gate.weight import RateBook, WeightBook
from trader_safebox.vault.clock import SystemClock
from trader_safebox.wire import GateEffect, Venue

BOOT = "11111111-2222-4333-8444-555555555555"


def stop_here() -> None:
    sys.stdout.write("READY\n")
    sys.stdout.flush()
    threading.Event().wait(120)


class StepJournal(Journal):
    def __init__(self, directory: Path, step: str) -> None:
        super().__init__(directory, boot_id=BOOT, clock=SystemClock())
        self.step = step

    def record(
        self,
        key: WriteKey,
        request_id: str,
        state: WriteState,
        *,
        action: WriteAction,
        status: int | None = None,
        body: str | None = None,
        phase: str | None = None,
    ) -> None:
        if self.step == "answered" and state is WriteState.SENT:
            stop_here()
        super().record(key, request_id, state, action=action, status=status, body=body, phase=phase)
        if (self.step, state) in {
            ("intent", WriteState.INTENT),
            ("hold", WriteState.WAITING_CLOCK),
            ("closed", WriteState.SENT),
        }:
            stop_here()


class StepGuard(RiskIncreasingRefused):
    def __init__(self, step: str) -> None:
        self.step = step

    def decide(
        self, request: wire.WriteRequest, canonical: venues.CanonicalRequest
    ) -> tuple[GateEffect, GuardCode | None]:
        found = super().decide(request, canonical)
        if self.step == "before_row":
            stop_here()
        return found


class StepDispatcher:
    def __init__(self, step: str) -> None:
        self.step = step

    def ready(self, venue: Venue) -> bool:
        del venue
        return True

    def send(
        self,
        venue: Venue,
        request: venues.CanonicalRequest,
        *,
        sign_basis_ms: int,
        protect: bool,
    ) -> Delivered:
        del venue, request, sign_basis_ms, protect
        if self.step == "in_send":
            stop_here()
        return Delivered(200, {}, b'{"status":"NEW"}')


def main() -> None:
    directory, step, client_id = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
    clock = SystemClock()
    clocks = ExchangeClocks(clock, lambda _venue: None)
    if step != "hold":
        now_ms = clock.now_utc_ns() // 1_000_000
        clocks.add_sample(
            Venue.BINANCE,
            server_ms=now_ms,
            sent_utc_ns=clock.now_utc_ns(),
            received_utc_ns=clock.now_utc_ns(),
            sent_mono_ns=clock.monotonic_ns(),
            received_mono_ns=clock.monotonic_ns(),
        )
    pipeline = GateWrite(
        journal=StepJournal(directory, step),
        clocks=clocks,
        weights=WeightBook(),
        rates=RateBook(),
        guard=StepGuard(step),
        dispatcher=StepDispatcher(step),
        view=NoView(),
        events=_Events(),
        clock=clock,
    )
    request = wire.WriteRequest(
        request_id="K1",
        venue=Venue.BINANCE,
        segment="USD_M",
        endpoint_id="BN-UM-ORDER-NEW",
        params={
            "symbol": "BTCUSDT",
            "side": "SELL",
            "type": "MARKET",
            "quantity": "1",
            "reduceOnly": "true",
            "newClientOrderId": client_id,
            "selfTradePreventionMode": "EXPIRE_MAKER",
        },
        client_id=client_id,
        intent_id=None,
        envelope=None,
    )
    pipeline.handle(request, role="core")
    stop_here()


class _Events:
    def record(self, kind: str, fields: object) -> None:
        del kind, fields


if __name__ == "__main__":
    main()
