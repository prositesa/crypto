"""Test doubles of the SI5 gate tests: a clock, an event sink, a recording dispatcher, requests.

None of these is a peer identity: peers come only from the kernel (admission at accept).
"""

import threading
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from trader_safebox import venues, wire
from trader_safebox.codes import GuardCode
from trader_safebox.gate.clock import ExchangeClocks
from trader_safebox.gate.journal import Journal
from trader_safebox.gate.server import (
    Delivered,
    GateWrite,
    Guard,
    NoView,
    OrderView,
    ProtectedPermit,
    RiskIncreasingRefused,
    SignedEntries,
    TwoStopsRefusal,
    Undelivered,
)
from trader_safebox.gate.weight import RateBook, WeightBook
from trader_safebox.wire import GateEffect, Venue

BOOT_A = "11111111-2222-4333-8444-555555555555"
BOOT_B = "99999999-8888-4777-8666-555555555555"
NOW_UTC_NS = 1_798_761_600_000_000_000  # 2027-01-01T00:00:00Z
ID_TAIL = "0123456789ABCDEFGHJKMNPQRS"


def own_id(role: str = "cls", attempt: int = 1) -> str:
    return f"{role}L{attempt:02d}{ID_TAIL}"


class FakeClock:
    """UTC and monotonic nanoseconds under the test's control (optionally stepping per read)."""

    def __init__(self, utc_ns: int = NOW_UTC_NS, mono_ns: int = 10**12, step_ns: int = 0) -> None:
        self.utc_ns = utc_ns
        self.mono_ns = mono_ns
        self.step_ns = step_ns
        self._lock = threading.Lock()

    def now_utc_ns(self) -> int:
        with self._lock:
            return self.utc_ns

    def monotonic_ns(self) -> int:
        with self._lock:
            self.mono_ns += self.step_ns
            self.utc_ns += self.step_ns
            return self.mono_ns

    def advance(self, ns: int) -> None:
        with self._lock:
            self.mono_ns += ns
            self.utc_ns += ns


class Events:
    def __init__(self) -> None:
        self.rows: list[tuple[str, dict[str, str | int]]] = []
        self._lock = threading.Lock()

    def record(self, kind: str, fields: Mapping[str, str | int]) -> None:
        with self._lock:
            self.rows.append((kind, dict(fields)))

    def kinds(self) -> list[str]:
        with self._lock:
            return [kind for kind, _ in self.rows]


@dataclass
class RecordingDispatcher:
    """Records every request it is asked to send; answers with ``answer``."""

    answer: Delivered | Undelivered = field(
        default_factory=lambda: Delivered(200, {"X-MBX-USED-WEIGHT-1M": "7"}, b'{"ok":true}')
    )
    is_ready: bool = True
    sent: list[tuple[Venue, venues.CanonicalRequest, int, bool]] = field(default_factory=list)

    def ready(self, venue: Venue) -> bool:  # noqa: ARG002 - the seam's signature
        return self.is_ready

    def send_protected(
        self,
        venue: Venue,
        request: venues.CanonicalRequest,
        *,
        sign_basis_ms: int,
        permit: ProtectedPermit,
    ) -> Delivered | Undelivered:
        try:
            if not permit.consume(venue, request):
                return Undelivered(wire.FaultPhase.CONNECT)
            return self.send(venue, request, sign_basis_ms=sign_basis_ms, protect=True)
        finally:
            permit.retire()

    def send(
        self,
        venue: Venue,
        request: venues.CanonicalRequest,
        *,
        sign_basis_ms: int,
        protect: bool,
    ) -> Delivered | Undelivered:
        self.sent.append((venue, request, sign_basis_ms, protect))
        return self.answer


class ReducingGuard:
    """A test guard (SI6 stand-in) that classifies every request as risk-reducing."""

    def decide(
        self,
        request: wire.WriteRequest,  # noqa: ARG002
        canonical: venues.CanonicalRequest,  # noqa: ARG002
    ) -> tuple[GateEffect, GuardCode | None]:
        return GateEffect.RISK_REDUCING, None


def known_clocks(clock: FakeClock, offset_ms: int = 250) -> ExchangeClocks:
    clocks = ExchangeClocks(clock, lambda _venue: None)
    for venue in Venue:
        clocks.add_sample(
            venue,
            server_ms=(clock.utc_ns // 1_000_000) + offset_ms,
            sent_utc_ns=clock.utc_ns - 1_000_000,
            received_utc_ns=clock.utc_ns + 1_000_000,
            sent_mono_ns=clock.mono_ns - 1_000_000,
            received_mono_ns=clock.mono_ns + 1_000_000,
        )
    return clocks


@dataclass
class Gate:
    pipeline: GateWrite
    journal: Journal
    dispatcher: RecordingDispatcher
    events: Events
    clock: FakeClock
    clocks: ExchangeClocks
    weights: WeightBook
    rates: RateBook


def make_gate(  # noqa: PLR0913 - one seam per GateWrite seam, all explicit
    directory: Path,
    *,
    clock: FakeClock | None = None,
    dispatcher: RecordingDispatcher | None = None,
    guard: Guard | None = None,
    view: OrderView | None = None,
    clocks: ExchangeClocks | None = None,
    entries: SignedEntries | None = None,
    two_stops: TwoStopsRefusal | None = None,
) -> Gate:
    the_clock = clock or FakeClock()
    the_dispatcher = dispatcher or RecordingDispatcher()
    events = Events()
    directory.mkdir(parents=True, exist_ok=True)
    journal = Journal(directory, boot_id=BOOT_A, clock=the_clock)
    the_clocks = clocks or known_clocks(the_clock)
    weights = WeightBook()
    rates = RateBook()
    pipeline = GateWrite(
        journal=journal,
        clocks=the_clocks,
        weights=weights,
        rates=rates,
        guard=guard or RiskIncreasingRefused(),
        dispatcher=the_dispatcher,
        view=view or NoView(),
        events=events,
        clock=the_clock,
        entries=entries,
        two_stops=two_stops,
    )
    return Gate(pipeline, journal, the_dispatcher, events, the_clock, the_clocks, weights, rates)


def write_request(
    endpoint_id: str,
    params: Mapping[str, str],
    *,
    client_id: str,
    segment: str = "USD_M",
    venue: Venue = Venue.BINANCE,
    request_id: str = "REQ1",
    envelope: wire.GateEnvelope | None = None,
) -> wire.WriteRequest:
    return wire.WriteRequest(
        request_id=request_id,
        venue=venue,
        segment=segment,
        endpoint_id=endpoint_id,
        params=dict(params),
        client_id=client_id,
        intent_id=None,
        envelope=envelope,
    )


def reduce_close(client_id: str | None = None, *, segment: str = "USD_M") -> wire.WriteRequest:
    """A Binance reduce-only MARKET close (provably risk-reducing for the SI5 stub)."""
    cid = client_id or own_id()
    row = "BN-UM-ORDER-NEW" if segment == "USD_M" else "BN-CM-ORDER-NEW"
    symbol = "BTCUSDT" if segment == "USD_M" else "BTCUSD_PERP"
    params = {
        "symbol": symbol,
        "side": "SELL",
        "type": "MARKET",
        "quantity": "1",
        "reduceOnly": "true",
        "newClientOrderId": cid,
    }
    if segment == "USD_M":
        params["selfTradePreventionMode"] = "EXPIRE_MAKER"
    return write_request(row, params, client_id=cid, segment=segment)


def limit_entry(client_id: str | None = None) -> wire.WriteRequest:
    """A Binance LIMIT entry (risk-increasing)."""
    cid = client_id or own_id("ent")
    return write_request(
        "BN-UM-ORDER-NEW",
        {
            "symbol": "BTCUSDT",
            "side": "BUY",
            "type": "LIMIT",
            "timeInForce": "GTC",
            "quantity": "0.001",
            "price": "50000",
            "newClientOrderId": cid,
            "selfTradePreventionMode": "EXPIRE_MAKER",
        },
        client_id=cid,
    )


def cancel(
    client_id: str, *, segment: str = "USD_M", request_id: str = "REQC"
) -> wire.WriteRequest:
    row = "BN-UM-ORDER-CANCEL" if segment == "USD_M" else "BN-CM-ORDER-CANCEL"
    symbol = "BTCUSDT" if segment == "USD_M" else "BTCUSD_PERP"
    return write_request(
        row,
        {"symbol": symbol, "origClientOrderId": client_id},
        client_id=client_id,
        segment=segment,
        request_id=request_id,
    )
