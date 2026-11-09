"""Shared helpers of the Bybit read adapter tests (multi-venue task MV7): captures and a client rig.

The captures in ``data`` are CAPTURED public Bybit answers and frames (see its README). The rig
builds a ``BybitMarketClient`` over ``ScriptedTransport``, an in-memory transport that answers by
path and records every request, and a ``ManualClock``: no socket, the budget and the clock are
exact, and every answer is scripted by the test.
"""

import json
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final

from trader.adapters.base.transport import (
    Deadlines,
    FaultClass,
    FaultPhase,
    FaultReason,
    HttpRequest,
    HttpResponse,
    Secret,
    TransportFault,
)
from trader.adapters.bybit.budget import RequestBudget
from trader.adapters.bybit.client import BybitReadClient
from trader.adapters.bybit.market_client import BybitMarketClient
from trader.adapters.bybit.parsing import decode_json
from trader.adapters.bybit.settings import BybitReadSettings
from trader_domain.clock import NS_PER_MS, NS_PER_S, ManualClock

DATA_DIR: Final = Path(__file__).resolve().parent / "data"
README: Final = DATA_DIR / "README.md"
SCRIPTED_ORIGIN: Final = "https://bybit.example.invalid"
START_UTC_NS: Final = 1_792_105_620_057 * NS_PER_MS
"""2026-10-15 23:07:00 UTC: about when the captures were taken (the venue time of the book)."""
START_MONO_NS: Final = 100 * NS_PER_S

type Handler = Callable[[HttpRequest], "HttpResponse | TransportFault"]


def capture(name: str) -> dict[str, Any]:
    """A capture file of DATA_DIR, as a JSON object."""
    document: dict[str, Any] = json.loads((DATA_DIR / name).read_text(encoding="utf-8"))
    return document


def compact(value: object) -> str:
    """``value`` as the compact JSON the venue sends (the captures keep key order)."""
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False)


def body_bytes(name: str) -> bytes:
    """The wire body of a REST capture (its stored ``body`` as compact JSON; "" stays empty)."""
    body = capture(name)["body"]
    if body == "":
        return b""
    return compact(body).encode("utf-8")


def payload(name: str) -> Any:
    """The body of a REST capture as the read pipeline decodes it (``Decimal`` for fractions)."""
    return decode_json(body_bytes(name))


def ws_messages(name: str) -> list[dict[str, Any]]:
    """The frames the venue SENT in a WebSocket capture, in arrival order."""
    return [entry["msg"] for entry in capture(name)["frames"] if entry.get("dir") != "out"]


def ws_texts(name: str) -> list[str]:
    """The frames the venue sent, as wire text."""
    return [compact(message) for message in ws_messages(name)]


def response(
    body: bytes | object,
    status: int = 200,
    headers: Sequence[tuple[str, str]] = (),
) -> HttpResponse:
    """An ``HttpResponse`` with ``body`` (bytes as they are, anything else as compact JSON)."""
    raw = body if isinstance(body, bytes) else compact(body).encode("utf-8")
    return HttpResponse(
        status=status,
        reason="SYNTHETIC",
        http_version="HTTP/1.1",
        headers=tuple(headers),
        body=raw,
        elapsed_ms=0,
    )


def captured(name: str, *, status: int | None = None) -> HttpResponse:
    """The captured answer ``name`` with its own HTTP status."""
    return response(body_bytes(name), status or capture(name)["header"]["http_status"])


def envelope(result: object, *, ret_code: int = 0, time_ms: int = 1_792_105_620_057) -> object:
    """A SYNTHETIC V5 envelope around ``result`` (for the answers the captures do not show)."""
    return {"retCode": ret_code, "retMsg": "", "result": result, "retExtInfo": {}, "time": time_ms}


def fault(phase: FaultPhase, reason: FaultReason = FaultReason.CONNECTION_RESET) -> TransportFault:
    """A SYNTHETIC transport fault of ``phase``."""
    fault_class = {
        FaultReason.DEADLINE_EXPIRED: FaultClass.TIMEOUT,
        FaultReason.MALFORMED_RESPONSE: FaultClass.PROTOCOL,
        FaultReason.RESPONSE_TOO_LARGE: FaultClass.PROTOCOL,
    }.get(reason, FaultClass.RESET)
    return TransportFault(phase, fault_class, reason, "SYNTHETIC fault")


def query_of(request: HttpRequest) -> dict[str, str]:
    """The query of a request with every value revealed (tests only)."""
    return {
        name: value.reveal() if isinstance(value, Secret) else value
        for name, value in request.query
    }


@dataclass
class ScriptedTransport:
    """Answers requests by path from a table; records every request it was given."""

    handlers: dict[str, Handler] = field(default_factory=dict)
    queues: dict[str, list[HttpResponse | TransportFault]] = field(default_factory=dict)
    requests: list[HttpRequest] = field(default_factory=list)
    deadlines_seen: list[Deadlines] = field(default_factory=list)
    closed: bool = False

    def on(self, path: str, handler: Handler | HttpResponse | TransportFault) -> None:
        """Script ``path``: a fixed response, a fault, or a function of the request."""
        if callable(handler):
            self.handlers[path] = handler
        else:
            self.handlers[path] = lambda _request: handler

    def queue(self, path: str, *answers: HttpResponse | TransportFault) -> None:
        """Answer ``path`` with ``answers`` in order (one each), then with its handler."""
        self.queues.setdefault(path, []).extend(answers)

    def paths(self) -> list[str]:
        """The paths requested so far, in order."""
        return [request.path for request in self.requests]

    async def send(self, request: HttpRequest, deadlines: Deadlines) -> HttpResponse:
        """Record the request and answer it from the script."""
        self.requests.append(request)
        self.deadlines_seen.append(deadlines)
        queued = self.queues.get(request.path)
        if queued:
            outcome = queued.pop(0)
        else:
            handler = self.handlers.get(request.path)
            if handler is None:
                raise AssertionError(f"no script for {request.path}")
            outcome = handler(request)
        if isinstance(outcome, TransportFault):
            raise outcome
        return outcome

    async def aclose(self) -> None:
        """Mark the transport closed."""
        self.closed = True


@dataclass
class Rig:
    """A market client and everything it stands on."""

    settings: BybitReadSettings
    clock: ManualClock
    budget: RequestBudget
    transport: ScriptedTransport
    read_client: BybitReadClient
    client: BybitMarketClient

    def used(self) -> int:
        """Requests charged to the pool in the current window."""
        return self.budget.snapshot().used_in_window

    def queries(self) -> list[dict[str, str]]:
        """The query of every request the transport was given, in order."""
        return [query_of(request) for request in self.transport.requests]


def rig(**overrides: Any) -> Rig:
    """A client over the scripted transport, a manual clock and short deadlines."""
    values: dict[str, Any] = {
        "rest_origin": SCRIPTED_ORIGIN,
        "connect_ms": 2_000,
        "write_ms": 2_000,
        "read_ms": 1_000,
        "total_ms": 6_000,
    }
    values.update(overrides)
    settings = BybitReadSettings(**values)
    clock = ManualClock(start_utc_ns=START_UTC_NS, start_monotonic_ns=START_MONO_NS)
    budget = settings.request_budget(clock)
    transport = ScriptedTransport()
    read_client = BybitReadClient(settings=settings, transport=transport, budget=budget)
    client = BybitMarketClient(read_client, clock=clock)
    return Rig(
        settings=settings,
        clock=clock,
        budget=budget,
        transport=transport,
        read_client=read_client,
        client=client,
    )
