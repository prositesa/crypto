"""Recorded public fixtures and a native seam spy, never live networking."""

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final

from trader.adapters.base.transport import Deadlines, HttpRequest, HttpResponse, TransportFault
from trader.adapters.okx.budget import RequestBudget
from trader.adapters.okx.client import OkxReadClient
from trader.adapters.okx.market_client import OkxMarketClient
from trader.adapters.okx.parsing import decode_json
from trader.adapters.okx.settings import OkxReadSettings
from trader_domain.clock import ManualClock

DATA: Final = Path(__file__).resolve().parents[3] / "fixtures" / "okx"
READ_UTC_NS: Final = 1_792_105_830_000_000_000


def capture(name: str) -> dict[str, Any]:
    """The complete capture, including provenance and projection columns."""
    value: dict[str, Any] = json.loads((DATA / name).read_text(encoding="utf-8"))
    return value


def payload(name: str) -> Any:
    """A body with strict Decimal decoding like the actual client."""
    return decode_json(json.dumps(capture(name)["body"]).encode("utf-8"))


def response(
    body: object, *, status: int = 200, headers: tuple[tuple[str, str], ...] = ()
) -> HttpResponse:
    """A captured or deliberately malformed synthetic answer."""
    raw = body if isinstance(body, bytes) else json.dumps(body).encode("utf-8")
    return HttpResponse(
        status=status,
        reason="SYNTHETIC",
        http_version="HTTP/1.1",
        headers=headers,
        body=raw,
        elapsed_ms=0,
    )


@dataclass
class ScriptedTransport:
    """A typed seam spy; assertions prove every sent request is native unsigned GET."""

    answer: HttpResponse | TransportFault = field(
        default_factory=lambda: response({"code": "0", "data": []})
    )
    requests: list[HttpRequest] = field(default_factory=list)

    async def send(self, request: HttpRequest, deadlines: Deadlines) -> HttpResponse:
        """Record without sockets, then return the scripted answer."""
        del deadlines
        self.requests.append(request)
        if isinstance(self.answer, TransportFault):
            raise self.answer
        return self.answer

    async def aclose(self) -> None:
        """Nothing was opened."""


@dataclass
class Rig:
    """Public composition with one deliberately shared budget."""

    clock: ManualClock
    budget: RequestBudget
    transport: ScriptedTransport
    read: OkxReadClient
    client: OkxMarketClient


def rig() -> Rig:
    """Build only in-memory seams, no live origin ever requested."""
    clock = ManualClock(start_utc_ns=READ_UTC_NS, start_monotonic_ns=0)
    settings = OkxReadSettings(rest_origin="https://okx.example.invalid")
    budget = RequestBudget(clock)
    transport = ScriptedTransport()
    read = OkxReadClient(transport, settings=settings, budget=budget)
    return Rig(clock, budget, transport, read, OkxMarketClient(read, clock=clock))
